#!/usr/bin/env python3
"""
load_tablet_sites.py - add tablet records to tblSite, marking what needs a look.

    python load_tablet_sites.py SOURCE CONNECT_STRING MAPPING.csv [--dry-run]

SOURCE is a CSV export or a folder of them; each file is read on its own.
MAPPING is tablet_to_postgres_columns.csv (tblSite column, CSV column).

Every record gets a fingerprint ("Load_Hash") of its filled-in values, so a
record is only dealt with once. A record is the same site as an accepted row
when name, place and date recorded all agree. Then, if its Last_Modif is later
than the row's Last_Modified, it replaces the row (the database keeps the old
version in tblSite_history). Otherwise it is ignored. A record without
Last_Modif never replaces anything.

A record matching no row is inserted, with "Load_Status" set to one of:

  new        no match found
  duplicate  looks like an existing site: same name, a similar name within
             1 km, or very close by. Names that differ only in a final number,
             letter or Upper/Lower/North... are taken to be neighbouring sites.
  invalid    no name, or coordinates missing or outside Laos and Thailand

No two rows may share a name (ignoring case, spaces and punctuation) or a short
ID (ignoring case). A new row whose name is taken is added with the time in
brackets, "Kiew Lom 2 [20261227094500]", and marked duplicate; a taken short ID
gets a number, "TPKN-2". A record that adds nothing to a row of the same name is
not added at all. The bracketed time is ignored when names are compared.

A tablet sends a village's name; tblSite stores its "Village_ID". The name is
looked up in tblVillage, allowing for capitals, spacing and a leading "Ban", and
using the province and district where villages share a name. A name that matches
no one village is reported: a new row then has no "Village_ID" (and keeps the
name while tblSite has "Vill_Name"), and an existing row keeps its village.

To reject a loaded row, leave it marked rather than deleting it, or it comes
back on the next run.
"""
import argparse
import csv
import difflib
import hashlib
import math
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from csv_to_postgres import _import_psycopg, normalize_csv_value, read_mapping

LAT_RANGE = (5.5, 22.6)     # Laos and Thailand
LON_RANGE = (97.3, 107.7)
NEARBY_METRES = 50
SIMILAR_NAME = 0.85
SIMILAR_WITHIN_METRES = 1000    # a merely similar name further off is another site
QUALIFIERS = {"upper", "lower", "north", "south", "east", "west", "ii", "iii", "iv"}
EMPTY = (None, "", 0, "0")  # an unticked box counts as empty
IGNORED_HEADERS = {"fid", "id", "Record_No", "SiteID", "geom", "X", "Y"}
ACCEPTED = (None, "", "new")            # rows a tablet record may replace
NEVER_CLEARED = ("Initial_Date",)
DATE_COLUMNS = ("Site_Date", "Initial_Date", "Last_Modified")
LAOS_TIME = timezone(timedelta(hours=7))


def canonical(value):
    """One spelling for each value, so that 2.50, 2.5 and '2.5' compare equal."""
    if value in EMPTY:
        return ""
    text = str(value).strip()
    try:
        number = float(text)
    except ValueError:
        return text
    return "" if number == 0 else format(number, ".10g")


def fingerprint(record):
    # only filled-in values, so that adding a field to the form changes nothing
    parts = sorted(f"{k}={canonical(v)}" for k, v in record.items() if canonical(v))
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


STAMP = re.compile(r"\s*\[\d{14}\]\s*$")   # added to make a repeated name unique


def unstamped(name):
    return STAMP.sub("", name or "")


def name_key(name):
    """What must be unique in Site_Name: the same as the database index."""
    return "".join(c for c in (name or "").lower() if c.isalnum())


def short_key(short):
    return name_key(short)


# kept exactly as typed: the database refuses stray spaces, for the user to fix
AS_TYPED = ("Site_Name", "Site_Short")


def plain_name(name):
    """For matching: a name without its stamp."""
    return name_key(unstamped(name))


def similar(a, b):
    if not a or not b:
        return False
    if a == b:
        return True
    # "... 1" and "... 2" are different sites
    if [c for c in a if c.isdigit()] != [c for c in b if c.isdigit()]:
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() >= SIMILAR_NAME


def split_qualifier(name):
    """'Tham Viet B' -> (['tham', 'viet'], ['b'])."""
    words = re.findall(r"\d+|[^\W\d_]+", unstamped(name).lower())
    end = len(words)
    while end > 1 and (words[end - 1].isdigit() or len(words[end - 1]) == 1
                       or words[end - 1] in QUALIFIERS):
        end -= 1
    return words[:end], words[end:]


def siblings(a, b):
    """Names told apart on purpose: A and B, 1 and 2, Upper and Lower."""
    (base_a, q_a), (base_b, q_b) = split_qualifier(a), split_qualifier(b)
    return "".join(base_a) == "".join(base_b) and q_a != q_b


def village_key(name):
    """"Ban Xieng Lek", "xienglek" and "Ban Xienglek" are one village."""
    return name_key(re.sub(r"^\s*ban\s+", "", name or "", flags=re.IGNORECASE))


def find_village(record, villages):
    """The one (Location_ID, name, district, province) the record names, or None."""
    wanted = (record.get("Vill_Name") or "").strip()
    hits = [v for v in villages if v[1] == wanted]
    if not hits and village_key(wanted):
        hits = [v for v in villages if village_key(v[1]) == village_key(wanted)]
    for column, at in (("province", 3), ("district", 2)):
        if len(hits) > 1 and record.get(column):
            there = [v for v in hits if name_key(v[at]) == name_key(record[column])]
            hits = there or hits
    return hits[0] if len(hits) == 1 else None


def coordinates(record):
    try:
        return float(record.get("Point_Y")), float(record.get("Point_X"))
    except (TypeError, ValueError):
        return None


def metres(a, b):
    if a is None or b is None:
        return math.inf
    dy = (a[0] - b[0]) * 111_320
    dx = (a[1] - b[1]) * 111_320 * math.cos(math.radians(a[0]))
    return math.hypot(dx, dy)


def parse_when(value):
    """A date or date and time, as Laos local time; None if empty or unreadable.

    Accepts year/month/day, as tablets export, and the month/day/year of the
    older records.
    """
    if isinstance(value, datetime):
        return value
    text = str(value or "").strip()
    m = re.match(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})(.*)$", text)
    if m:
        year, month, day, rest = m.groups()
    else:
        m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})(.*)$", text)
        if not m:
            return None
        month, day, year, rest = m.groups()
    year = int(year) + (2000 if len(year) == 2 else 0)
    hour = minute = second = 0
    zone = None
    t = re.match(r"[ T]+(\d{1,2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?\s*([AP]M)?\s*(Z|[+-]\d{2}:?\d{2})?",
                 rest, re.IGNORECASE)
    if t:
        hour, minute, second = int(t[1]), int(t[2]), int(t[3] or 0)
        if t[4]:
            hour = hour % 12 + (12 if t[4].upper() == "PM" else 0)
        zone = t[5]
    try:
        when = datetime(year, int(month), int(day), hour, minute, second)
    except ValueError:
        return None
    if zone:
        digits = zone.upper().replace("Z", "+0000").replace(":", "")
        offset = timedelta(hours=int(digits[1:3]), minutes=int(digits[3:]))
        when = when.replace(tzinfo=timezone(-offset if digits[0] == "-" else offset))
        when = when.astimezone(LAOS_TIME).replace(tzinfo=None)
    return when


def day_of(value):
    when = parse_when(value)
    return when.date() if when else None


def same_value(a, b):
    a, b = canonical(a), canonical(b)
    try:
        # the database keeps about seven digits of a number
        return math.isclose(float(a), float(b), rel_tol=1e-6)
    except ValueError:
        return a == b


def same(column, a, b):
    if column == "Site_Date" and day_of(a) and day_of(b):
        return day_of(a) == day_of(b)
    if column in DATE_COLUMNS and parse_when(a) and parse_when(b):
        return parse_when(a) == parse_when(b)
    return same_value(a, b)


def adds_nothing(record, row):
    return all(same(k, v, row.get(k)) for k, v in record.items()
               if canonical(v) and k != "Last_Modified"
               and not (k == "Site_Name" and plain_name(v) == plain_name(row.get(k))))


def taken(column, value, rows, but=None):
    """Whether another row already has this name or short ID."""
    key = name_key if column == "Site_Name" else short_key
    wanted = key(value)
    return bool(wanted) and any(key(r.get(column)) == wanted for r in rows if r is not but)


def make_unique(record, rows, now):
    """A record ready to add, and what had to be changed."""
    out, notes = dict(record), []
    name = record.get("Site_Name")
    if taken("Site_Name", name, rows):
        when = now
        while True:
            out["Site_Name"] = f"{unstamped(name)} [{when:%Y%m%d%H%M%S}]"
            if not taken("Site_Name", out["Site_Name"], rows):
                break
            when += timedelta(seconds=1)
        notes.append(f"name taken, added as '{out['Site_Name']}'")
    short = record.get("Site_Short")
    if taken("Site_Short", short, rows):
        number = 2
        while taken("Site_Short", f"{short}-{number}", rows):
            number += 1
        out["Site_Short"] = f"{short}-{number}"
        notes.append(f"short ID '{short}' taken, added as '{out['Site_Short']}'")
    return out, notes


def classify(record, rows):
    """Return (status, matching row or None, note)."""
    name = plain_name(record.get("Site_Name"))
    here = coordinates(record)
    if not name:
        return "invalid", None, "no site name"
    if here is None:
        return "invalid", None, "no coordinates"
    if not (LAT_RANGE[0] <= here[0] <= LAT_RANGE[1] and LON_RANGE[0] <= here[1] <= LON_RANGE[1]):
        return "invalid", None, "coordinates outside Laos and Thailand"

    scored = []
    neighbour = ""
    for row in rows:
        if row.get("Load_Status") == "invalid":
            continue
        other = plain_name(row.get("Site_Name"))
        distance = metres(here, coordinates(row))
        same_name = name == other
        if not same_name and siblings(record.get("Site_Name"), row.get("Site_Name")):
            if distance <= NEARBY_METRES:
                neighbour = (f"{distance:.0f} m from Record_No {row['Record_No']} "
                             f"'{row.get('Site_Name')}', taken to be a separate site")
            continue
        close_name = similar(name, other) and (distance <= SIMILAR_WITHIN_METRES
                                               or math.isinf(distance))
        if same_name or close_name or distance <= NEARBY_METRES:
            is_same = (same_name and distance <= NEARBY_METRES
                       and row.get("Load_Status") in ACCEPTED
                       and day_of(record.get("Site_Date")) == day_of(row.get("Site_Date")))
            scored.append((not is_same, not same_name, distance, row))
    if not scored:
        return "new", None, neighbour
    scored.sort(key=lambda s: s[:3])
    differs, _, distance, row = scored[0]
    where = "no coordinates" if math.isinf(distance) else f"{distance:.0f} m away"
    note = f"matches Record_No {row['Record_No']} '{row.get('Site_Name')}' ({where})"
    return ("duplicate" if differs else "same"), row, note


def read_records(source, mapping):
    source = Path(source)
    files = sorted(source.iterdir()) if source.is_dir() else [source]
    for path in files:
        if path.suffix.lower() != ".csv":
            print(f"skipped, not a .csv file: {path.name}")
            continue
        try:
            with open(path, newline="", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                headers = reader.fieldnames or []
                rows = list(reader)
        except (UnicodeDecodeError, csv.Error) as e:
            print(f"ERROR, could not read {path.name}: {e}")
            continue
        columns = [(t, c) for t, c in mapping if c in headers]
        if "Site_Name" not in [t for t, _ in columns]:
            print(f"ERROR, no site name column, file skipped: {path.name}")
            continue
        unmapped = [h for h in headers if h not in {c for _, c in mapping} | IGNORED_HEADERS]
        if unmapped:
            print(f"WARNING, {path.name}: not in the mapping file, so NOT loaded: {', '.join(unmapped)}")
        absent = [c for _, c in mapping if c not in headers]
        if absent:
            print(f"WARNING, {path.name}: column not in this file, so left empty: {', '.join(absent)}")
        for number, row in enumerate(rows, start=2):
            record = {t: normalize_csv_value(row.get(c), True) for t, c in columns}
            for t, c in columns:
                if t in AS_TYPED and record[t] is not None:
                    record[t] = row[c]
            for column in ("Initial_Date", "Last_Modified"):
                if record.get(column):
                    when = parse_when(record[column])
                    if not when:
                        print(f"WARNING, {path.name} line {number}: unreadable {column} '{record[column]}' ignored")
                    record[column] = when and when.isoformat(sep=" ")
            if any(canonical(v) for v in record.values()):
                yield f"{path.name} line {number}", record


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("source")
    parser.add_argument("conn")
    parser.add_argument("mapping_csv")
    parser.add_argument("--dry-run", action="store_true", help="report, but change nothing")
    args = parser.parse_args()

    db, sql, connect = _import_psycopg()
    mapping = read_mapping(args.mapping_csv)
    conn = connect(args.conn)
    cur = conn.cursor()

    def insert(record):
        cur.execute(sql.SQL('INSERT INTO "tblSite" ({}) VALUES ({}) RETURNING "Record_No"').format(
            sql.SQL(", ").join(map(sql.Identifier, record)),
            sql.SQL(", ").join(sql.Placeholder() * len(record))), list(record.values()))
        return cur.fetchone()[0]

    def update(record_no, changes):
        cur.execute(sql.SQL('UPDATE "tblSite" SET {} WHERE "Record_No" = %s').format(
            sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(k)) for k in changes)),
            list(changes.values()) + [record_no])

    cur.execute('SELECT * FROM "tblSite"')
    names = [d[0] for d in cur.description]
    rows = [dict(zip(names, r)) for r in cur.fetchall()]
    if "Load_Hash" not in names or "Load_Status" not in names:
        sys.exit("ERROR: run database/2026-12-23_add_tblSite_load_columns.sql first")
    seen = {r["Load_Hash"] for r in rows if r["Load_Hash"]}
    cur.execute("SELECT data_type FROM information_schema.columns "
                "WHERE table_name = 'tblSite' AND column_name = 'Village_ID'")
    kind = cur.fetchone()
    villages = None             # None: a database from before villages had IDs
    if kind and kind[0] == "integer":
        cur.execute('SELECT "Location_ID", "Village_Name", "District", "Province" FROM "tblVillage"')
        villages = cur.fetchall()

    counts = Counter()
    for where, record in read_records(args.source, mapping):
        digest = fingerprint(record)
        if digest in seen:
            counts["already loaded"] += 1
            continue
        status, match, note = classify(record, rows)
        label = f"{where}: '{record.get('Site_Name') or ''}'"
        # after the fingerprint, which stays that of what the tablet sent
        if villages is not None:
            typed = record.get("Vill_Name")
            found = find_village(record, villages) if typed else None
            if found:
                record.update(Village_ID=found[0], Vill_Name=found[1])
            elif typed:
                counts["village not found"] += 1
                kept = status == "same" and match.get("Village_ID")
                print(f"village   {label}  '{typed}' matches no one village"
                      + (f"; Record_No {match['Record_No']} keeps its village" if kept else ""))
                if kept:
                    record.pop("Vill_Name")
            if "Vill_Name" not in names:
                record.pop("Vill_Name", None)
        cur.execute("SAVEPOINT one_record")
        try:
            if status == "same":
                incoming = parse_when(record.get("Last_Modified"))
                current = parse_when(match.get("Last_Modified"))
                differs = [k for k, v in record.items()
                           if k != "Last_Modified" and not same(k, v, match.get(k))
                           and not (k in NEVER_CLEARED and not canonical(v))]
                if incoming and (current is None or incoming > current):
                    changes = {k: record[k] for k in differs}
                    if "Vill_Name" in changes and villages is not None:
                        changes["Village_ID"] = record.get("Village_ID")
                    # never take a name or short ID that another row has
                    for column in ("Site_Name", "Site_Short"):
                        if column in changes and taken(column, changes[column], rows, but=match):
                            print(f"kept      Record_No {match['Record_No']}  {column} '{match.get(column)}': "
                                  f"'{changes.pop(column)}' is taken")
                            differs.remove(column)
                    changes.update(Last_Modified=record["Last_Modified"], Load_Hash=digest)
                    update(match["Record_No"], changes)
                    match.update(changes)
                    if differs:
                        counts["replaced"] += 1
                        print(f"replaced  Record_No {match['Record_No']}  {label}  changed {', '.join(differs)}")
                    else:
                        counts["adds nothing"] += 1
                    seen.add(digest)
                elif adds_nothing(record, match):
                    if not match.get("Load_Hash"):
                        update(match["Record_No"], {"Load_Hash": digest})
                        match["Load_Hash"] = digest
                    counts["adds nothing"] += 1
                    seen.add(digest)
                else:
                    reason = "no Last_Modif" if not incoming else "not newer than the database"
                    counts[f"ignored, {reason}"] += 1
                    print(f"ignored   Record_No {match['Record_No']}  {label}  {reason}; differs in {', '.join(differs)}")
            elif any(plain_name(r.get("Site_Name")) == plain_name(record.get("Site_Name"))
                     and plain_name(record.get("Site_Name")) and adds_nothing(record, r)
                     for r in rows):
                counts["adds nothing"] += 1
                seen.add(digest)
            else:
                new_row, notes = make_unique(record, rows, datetime.now(LAOS_TIME))
                if notes:
                    if taken("Site_Name", record.get("Site_Name"), rows) and status != "invalid":
                        status = "duplicate"
                    note = "; ".join(filter(None, [note, *notes]))
                new_row.update(Load_Status=status, Load_Hash=digest)
                new_row["Record_No"] = insert(new_row)
                rows.append(new_row)
                counts[status] += 1
                seen.add(digest)
                print(f"{status:9} Record_No {new_row['Record_No']}  {label}  {note}")
            cur.execute("RELEASE SAVEPOINT one_record")
        except db.Error as e:
            cur.execute("ROLLBACK TO SAVEPOINT one_record")
            counts["FAILED"] += 1
            why = str(e).splitlines()[0]
            if str(getattr(getattr(e, "diag", None), "constraint_name", "")).endswith("_spaces"):
                why = ("the site name or short ID has a space at the start or end, two spaces together, "
                       "or a tab: correct it on the tablet or in the file and load again")
            print(f"FAILED    {label}  {why}")

    if args.dry_run:
        conn.rollback()
    else:
        conn.commit()
    conn.close()
    print(("DRY RUN, nothing saved. " if args.dry_run else "")
          + ", ".join(f"{k}: {v}" for k, v in sorted(counts.items())) if counts
          else "no tablet records found")
    return 1 if counts["FAILED"] else 0


if __name__ == "__main__":
    sys.exit(main())

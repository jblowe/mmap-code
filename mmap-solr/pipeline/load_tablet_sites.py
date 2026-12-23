#!/usr/bin/env python3
"""
load_tablet_sites.py - add tablet records to tblSite, marking what needs a look.

    python load_tablet_sites.py SOURCE CONNECT_STRING MAPPING.csv [--dry-run]

SOURCE is a CSV export or a folder of them; each file is read on its own.
MAPPING is tablet_to_postgres_columns.csv (tblSite column, CSV column).

Every record gets a fingerprint ("Load_Hash") of its filled-in values. A record
already loaded, or one that adds nothing to the site it matches, is skipped.
Everything else is inserted, with "Load_Status" set to one of:

  new        no match found
  known      same name, place and date as an existing site, but values differ
  duplicate  looks like an existing site: similar name, or very close by
  invalid    no name, or coordinates missing or outside Laos and Thailand

Existing rows are never changed, apart from noting a fingerprint on a row that
already holds everything in the tablet record. To reject a loaded row, leave it
marked rather than deleting it, or it comes back on the next run.
"""
import argparse
import csv
import difflib
import hashlib
import math
import sys
from collections import Counter
from pathlib import Path

from csv_to_postgres import _import_psycopg, normalize_csv_value, read_mapping

LAT_RANGE = (5.5, 22.6)     # Laos and Thailand
LON_RANGE = (97.3, 107.7)
NEARBY_METRES = 50
SIMILAR_NAME = 0.85
EMPTY = (None, "", 0, "0")  # an unticked box counts as empty
IGNORED_HEADERS = {"fid", "id", "Record_No", "geom", "X", "Y"}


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


def plain_name(name):
    return "".join(c for c in (name or "").lower() if c.isalnum())


def similar(a, b):
    if not a or not b:
        return False
    if a == b:
        return True
    # "... 1" and "... 2" are different sites
    if [c for c in a if c.isdigit()] != [c for c in b if c.isdigit()]:
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() >= SIMILAR_NAME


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


def plain_date(value):
    return "".join(c for c in str(value or "") if c.isdigit())[:8]


def same_value(a, b):
    a, b = canonical(a), canonical(b)
    try:
        # the database keeps about seven digits of a number
        return math.isclose(float(a), float(b), rel_tol=1e-6)
    except ValueError:
        return a == b


def adds_nothing(record, row):
    return all(same_value(v, row.get(k)) for k, v in record.items() if canonical(v))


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
    for row in rows:
        if row.get("Load_Status") == "invalid":
            continue
        other = plain_name(row.get("Site_Name"))
        distance = metres(here, coordinates(row))
        same_name = name == other
        if same_name or similar(name, other) or distance <= NEARBY_METRES:
            scored.append((not same_name, distance, row))
    if not scored:
        return "new", None, ""
    scored.sort(key=lambda s: s[:2])
    other_name, distance, row = scored[0]
    where = "no coordinates" if math.isinf(distance) else f"{distance:.0f} m away"
    note = f"matches Record_No {row['Record_No']} '{row.get('Site_Name')}' ({where})"
    if (not other_name and distance <= NEARBY_METRES
            and plain_date(record.get("Site_Date")) == plain_date(row.get("Site_Date"))):
        return "known", row, note
    return "duplicate", row, note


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

    cur.execute('SELECT * FROM "tblSite"')
    names = [d[0] for d in cur.description]
    rows = [dict(zip(names, r)) for r in cur.fetchall()]
    if "Load_Hash" not in names or "Load_Status" not in names:
        sys.exit("ERROR: run database/2026-12-23_add_tblSite_load_columns.sql first")
    seen = {r["Load_Hash"] for r in rows if r["Load_Hash"]}

    counts = Counter()
    for where, record in read_records(args.source, mapping):
        digest = fingerprint(record)
        if digest in seen:
            counts["already loaded"] += 1
            continue
        status, match, note = classify(record, rows)
        label = f"{where}: '{record.get('Site_Name') or ''}'"
        cur.execute("SAVEPOINT one_record")
        try:
            if match is not None and adds_nothing(record, match):
                if not match.get("Load_Hash"):
                    cur.execute('UPDATE "tblSite" SET "Load_Hash" = %s WHERE "Record_No" = %s',
                                (digest, match["Record_No"]))
                    match["Load_Hash"] = digest
                counts["adds nothing"] += 1
            else:
                new_row = dict(record, Load_Status=status, Load_Hash=digest)
                new_row["Record_No"] = insert(new_row)
                rows.append(new_row)
                counts[status] += 1
                if status == "known":
                    changed = [k for k, v in record.items()
                               if canonical(v) and not same_value(v, match.get(k))]
                    note += "; differs in " + ", ".join(changed)
                print(f"{status:9} Record_No {new_row['Record_No']}  {label}  {note}")
            seen.add(digest)
            cur.execute("RELEASE SAVEPOINT one_record")
        except db.Error as e:
            cur.execute("ROLLBACK TO SAVEPOINT one_record")
            counts["FAILED"] += 1
            print(f"FAILED    {label}  {str(e).splitlines()[0]}")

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

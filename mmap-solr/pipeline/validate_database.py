#!/usr/bin/env python3
"""
validate_database.py - report inconsistencies in the database and photo folders.

    python3 validate_database.py PHOTO_DIR [--photo-list FILE] [--out DIR]

PHOTO_DIR holds originals/, derivatives/ and user_photos/. CONNECT_STRING names the database.
--photo-list is mmap-site-photos.csv from reload_sites_core.sh; it shows what
the pipeline did with each image. The report is written to DIR as
site_photo_and_database_review_<date>.md and .txt, so that each day's are kept,
and copied to --publish (an rclone path) when that is given: first what is in the
folders and what matched, then the findings. Nothing is changed. Findings do not make the
exit status non-zero.

Easiest to run as: ./update_mmap.sh --validate
"""
import argparse
import csv
import difflib
import hashlib
import os
import subprocess
import sys
import textwrap
import unicodedata
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from csv_to_postgres import _import_psycopg
from generate_site_catalog import IMAGE_TYPES
from load_tablet_sites import day_of, plain_name

# tables with a Site_Name column that is not a reference to tblSite
NOT_REFERENCES = {
    "tblSite",
    "tblDubious_SuspectSites",      # its own list of suspect sites
    "MMAPSite2013", "RevisitedXY", "tblSites2016-2017",     # old site lists
}
# as in build_derivatives.sh
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".gif", ".tif", ".tiff", ".webp", ".pdf"}
MADE_AS_JPG = {".pdf", ".tif"}
CATALOG_FOLDERS = [label for label, _ in IMAGE_TYPES] + ["Map"]
SHOWN_TYPES = {field[:-len("_THUMBNAILS_ss")] for _, field in IMAGE_TYPES} | {"Map"}
SITE_FOLDER = re.compile(r"^(\d{4})[-_](\d{2})[-_](\d{2}) +(.+)$")
# the workarounds in reload_sites_core.sh that make folder names fit: what the
# folder path looks like, and what the pipeline does with it. Keep in step.
WORKAROUNDS = [
    # commented out: old folder names, renamed in Box 2026-12-29
    (r"^extra_maps/", "extra_maps/", "images skipped"),
    (r"^missing_site_name/", "missing_site_name/", "next folder down taken as the site; no date"),
    # (r"Articts", "Articts", "read as Artifacts"),
    (r"/\d+\. ", "numbered folder, e.g. '1. General view'", "number removed"),
    (r"General V", "General View", "read as General view"),
    # (r"(?i)Studio Artifacts shot", "Studio Artifacts shot", "read as Studio artifact shot"),
    # (r"(?i)Studio Individual +Shot Art", "Studio Individual Shot Art", "read as Studio artifact shot"),
    # (r"(?i)Studio Bag Shot Art", "Studio Bag Shot Art, ... Artifact", "read as Studio bag shot"),
    # (r"(?i)Studio Bag shot(?! Art)", "Studio Bag shot",
    #  "read as Studio bag shot"),
    # (r"(?i)Artifacts/(Studio (Artifacts shot|Individual +Shot Art|Bag shot)|In situ Artifact)",
    #  "studio or in situ folder inside Artifacts/", "the Artifacts/ level is dropped"),
    (r"(?i)In situ Artifacts?|Artifacts in situ|Artifacts {2,}on site",
     "other wordings of Artifacts on site", "read as Artifacts on site"),
]


# ---------------------------------------------------------------- report model

class Section:
    def __init__(self, number, title):
        self.number, self.title = number, title
        self.blocks = []
        self.counts = []        # (what, how many) for the summary

    def count(self, what, n):
        self.counts.append((what, n))

    def note(self, text):
        self.blocks.append(("note", text))

    def table(self, title, headers, rows, totals=None):
        """A table with a heading; says "none" when there are no rows."""
        self.blocks.append(("table", title, headers, [[str(c) for c in r] for r in rows],
                            [str(c) for c in totals] if totals else None))

    def names(self, title, names):
        self.blocks.append(("names", title, list(names)))


# heads the table of counts when the overview goes ahead of it
FINDINGS = "DISCREPANCIES NOTED IN DATABASE AND IN PHOTOS"


def markdown(header, sections, overview=()):
    def cell(value):
        return value.replace("|", "\\|")

    def table(headers, rows):
        yield "| " + " | ".join(headers) + " |"
        yield "|" + "---|" * len(headers)
        for row in rows:
            yield "| " + " | ".join(map(cell, row)) + " |"

    out = [f"# {header[0]}", ""] + [f"- {line}" for line in header[1:]]

    def blocks(s):
        for block in s.blocks:
            out.append("")
            if block[0] == "note":
                out.append(block[1])
            elif block[0] == "table":
                _, title, headers, rows, totals = block
                out.extend([f"### {title} ({len(rows)})", ""])
                out.extend(table(headers, rows + ([totals] if totals else [])) if rows else ["None."])
            else:
                _, title, names = block
                out.extend([f"### {title} ({len(names)})", "", ", ".join(names) or "None."])

    for s in overview:
        out.extend(["", f"## {s.title}"])
        blocks(s)
    out += ["", f"## {FINDINGS}" if overview else "## Summary", ""]
    out += table(["Check", "Finding", "Count"], summary_rows(sections))
    for s in sections:
        out += ["", f"## {s.number}. {s.title}"]
        blocks(s)
    return "\n".join(out) + "\n"


# characters on a line of the .txt reports: A4 portrait in 10 pt Courier, 2 cm margins
WIDTH = 80


def width(text):
    """Columns the text takes: Lao and Thai marks sit above or below a letter."""
    return sum(unicodedata.category(c) not in ("Mn", "Me", "Cf") for c in text)


def wrap(text, limit, indent=""):
    """Lines no wider than limit; a word too long for a line is broken."""
    lines, line = [], ""
    for word in text.split():
        joined = f"{line} {word}" if line else word
        if width((indent if lines else "") + joined) <= limit:
            line = joined
            continue
        if line:
            lines.append(line)
            line = ""
        room = limit - (len(indent) if lines else 0)
        while width(word) > room:
            cut = room
            while cut < len(word) and width(word[:cut + 1]) <= room:
                cut += 1
            # at a / or _ when there is one, as in a path
            at = max(word.rfind(c, 0, cut) for c in "/_") + 1
            cut = at if at > cut // 2 else cut
            lines.append(word[:cut])
            word = word[cut:]
            room = limit - len(indent)
        line = word
    lines.append(line)
    return lines[:1] + [indent + extra for extra in lines[1:]]


def text_table(headers, rows):
    """The table within WIDTH: the widest columns are wrapped, numbers never."""
    columns = range(len(headers))
    numeric = [all(re.fullmatch(r"[\d,]*%?", r[i]) for r in rows) for i in columns]
    widths = [max(width(r[i]) for r in [headers] + rows) for i in columns]
    # a number column is as wide as its numbers or the longest word of its heading
    for i in columns:
        if numeric[i]:
            widths[i] = max([width(w) for w in headers[i].split()] + [width(r[i]) for r in rows])
    # close the columns up when the table would not otherwise fit
    gap = " " * (1 if sum(widths) + 2 * len(headers) > WIDTH else 2)
    room = WIDTH - 2 - len(gap) * (len(headers) - 1)
    while sum(widths) > room:
        wide = [i for i in columns if not numeric[i] and widths[i] > 8]
        if not wide:
            break
        widths[max(wide, key=widths.__getitem__)] -= 1

    def lines(row):
        cells = [wrap(c, w) for c, w in zip(row, widths)]
        for n in range(max(map(len, cells))):
            parts = [c[n] if n < len(c) else "" for c in cells]
            parts = [" " * (w - width(c)) + c if num else c + " " * (w - width(c))
                     for c, w, num in zip(parts, widths, numeric)]
            yield ("  " + gap.join(parts)).rstrip()

    yield from lines(headers)
    yield from lines(["-" * w for w in widths])
    for row in rows:
        yield from lines(row)


def plain_text(header, sections, overview=()):
    out = [header[0], "=" * len(header[0])]
    for line in header[1:]:
        out.extend(wrap(line, WIDTH, "  "))

    def section(title, s):
        out.extend(["", "", *wrap(title, WIDTH), "-" * min(len(title), WIDTH)])
        for block in s.blocks:
            out.append("")
            if block[0] == "note":
                out.extend(wrap(block[1], WIDTH))
            elif block[0] == "table":
                _, heading, headers, rows, totals = block
                out.extend(wrap(f"{heading} ({len(rows)})", WIDTH))
                out.extend(text_table(headers, rows + ([totals] if totals else [])) if rows
                           else ["  None."])
            else:
                _, heading, names = block
                out.extend(wrap(f"{heading} ({len(names)})", WIDTH))
                out.extend("  " + line for line in wrap(", ".join(names) or "None.", WIDTH - 2))

    for s in overview:
        section(s.title.upper(), s)
    heading = FINDINGS if overview else "SUMMARY"
    out += ["", "", heading, "-" * len(heading)]
    out.extend(text_table(["Check", "Finding", "Count"], summary_rows(sections)))
    for s in sections:
        section(f"{s.number}. {s.title.upper()}", s)
    return "\n".join(out) + "\n"


def write_reports(out, name, header, sections, overview=()):
    """name_<today>.md and .txt in out, so that reports accumulate. Returns the paths."""
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for suffix, render in ((".md", markdown), (".txt", plain_text)):
        paths.append(out / f"{name}_{datetime.now():%Y-%m-%d}{suffix}")
        paths[-1].write_text(render(header, sections, overview), encoding="utf-8", errors="replace")
    return paths


def publish(paths, folder):
    """Copy the reports into folder, an rclone path."""
    for path in paths:
        done = subprocess.run(["rclone", "copyto", str(path), f"{folder.rstrip('/')}/{path.name}"],
                              capture_output=True, text=True, errors="replace")
        if done.returncode:
            raise RuntimeError(f"could not copy {path.name} to {folder}: {done.stderr.strip()[-400:]}")


def summary_rows(sections):
    return [[str(s.number), what, f"{n:,}"] for s in sections for what, n in s.counts]


# ---------------------------------------------------------------- the data

def nfc(text):
    return unicodedata.normalize("NFC", text)


def blank(value):
    return value is None or not str(value).strip()


def closest(value, names):
    """The known name most likely meant by a value that matches none exactly."""
    wanted = plain_name(value)
    for name in names:
        if plain_name(name) == wanted:
            return name
    plain = {plain_name(n): n for n in names}
    close = difflib.get_close_matches(wanted, list(plain), n=1, cutoff=0.9)
    return plain[close[0]] if close else ""


def read_database(conn_string):
    _, sql, connect = _import_psycopg()
    conn = connect(conn_string)
    cur = conn.cursor()
    cur.execute("SET TRANSACTION READ ONLY")

    def query(statement):
        cur.execute(statement)
        return cur.fetchall()

    # the view leaves out tablet records not (yet) accepted, as the catalog does
    sites = [dict(zip(("no", "name", "short", "village", "date"), row)) for row in query(
        'SELECT "Record_No", "Site_Name", "Site_Short", "Vill_Name", "Site_Date" '
        'FROM sites_for_report ORDER BY "Record_No"')]
    set_aside = query('SELECT count(*) FROM "tblSite"')[0][0] - len(sites)
    villages = query('SELECT "Record_No", "Village_Name" FROM "tblVillage" ORDER BY "Record_No"')
    references = {}
    for (table,) in query(
            "SELECT c.table_name FROM information_schema.columns c "
            "JOIN information_schema.tables t USING (table_schema, table_name) "
            "WHERE c.table_schema = 'public' AND c.column_name = 'Site_Name' "
            "AND t.table_type = 'BASE TABLE' ORDER BY 1"):
        if table in NOT_REFERENCES or table.startswith("tblSite_"):
            continue
        cur.execute(sql.SQL('SELECT "Site_Name", count(*) FROM {} GROUP BY 1').format(sql.Identifier(table)))
        references[table] = cur.fetchall()
    conn.close()
    return sites, set_aside, villages, references


def read_tree(root, on_disk=None):
    """
    {relative path: size} of the files, and the hidden files other than .DS_Store.
    Paths are NFC; on_disk collects the real name of any that are stored otherwise.
    """
    files, hidden = {}, []
    for folder, dirs, names in os.walk(root):
        dirs.sort()
        for name in sorted(names):
            path = os.path.join(folder, name)
            relative = nfc(os.path.relpath(path, root).replace(os.sep, "/"))
            if any(part.startswith(".") for part in relative.split("/")):
                if name != ".DS_Store":
                    hidden.append(relative)
                continue
            if on_disk is not None and os.path.relpath(path, root) != relative:
                on_disk[relative] = os.path.relpath(path, root)
            try:
                files[relative] = os.path.getsize(path)
            except OSError:
                files[relative] = 0         # a broken link
    return files, hidden


def in_old_folder(path):
    """Old-* folders are kept on the drive but ignored: no derivatives, no findings."""
    return any(part.lower().startswith("old-") for part in path.split("/")[:-1])


def is_image(path):
    return os.path.splitext(path)[1].lower() in IMAGE_SUFFIXES


def read_photo_list(path):
    """{image path: type the pipeline gave it}"""
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        rows = csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
        return {nfc(r["THUMBNAIL_ss"]): r["TYPE_s"] for r in rows if r.get("TYPE_s")}


def pipeline_view(paths):
    """
    The images as reload_sites_core.sh reads them: yields (path, site folder,
    parts from the site folder down). extra_maps/ and any Old- path are skipped,
    and under missing_site_name/ the next folder down is taken as the site.
    """
    for path in paths:
        parts = path.split("/")
        if not is_image(path) or len(parts) < 2 or "old-" in path.lower() or parts[0] == "extra_maps":
            continue
        if parts[0] == "missing_site_name" and len(parts) > 2:
            yield path, "/".join(parts[:2]), parts[1:]
        else:
            yield path, parts[0], parts


# ---------------------------------------------------------------- what is there

def photo_records(photo_dir, sites):
    """
    {folder: {path: record}} of the photos in user_photos/ and originals/, read
    as the nightly photo run reads them; its cache saves reading them again.
    """
    import nightly_photos as np         # here because it imports this module

    cache_file = photo_dir / "nightly-photos-cache.json"
    cache = np.load_json(cache_file)    # not saved: this report changes nothing
    names = {nfc(" ".join(str(r["name"]).split())) for r in sites if not blank(r["name"])}
    found = {}
    for key, folder in (("users", "user_photos"), ("originals", "originals")):
        if (photo_dir / folder).is_dir():
            records = np.read_photos(photo_dir / folder, cache.get(key, {}), names)
            found[key] = {p: r for p, r in records.items() if key == "users" or not in_old_folder(p)}
    return found


def inventory(photo_dir, sites, villages, references, records, derivatives, authors):
    """
    The sections that go ahead of the findings: what the three photo folders
    hold, what did match, and the authors, subjects and sites in use.
    derivatives is {path: size}.
    """
    from nightly_photos import author_known, subject_label, user_of

    photos = {k: {p: r for p, r in found.items() if "other" not in r} for k, found in records.items()}
    users, originals = photos.get("users", {}), photos.get("originals", {})
    images = [p for p in derivatives if is_image(p)]
    names = {nfc(" ".join(str(r["name"]).split())) for r in sites if not blank(r["name"])}

    def of(n, total):
        return [f"{n:,}", f"{total:,}", f"{100 * n // total}%" if total else ""]

    def size(folder, paths):
        total = 0
        for p in paths:
            try:
                total += os.path.getsize(photo_dir / folder / p)
            except OSError:
                pass
        return f"{total / 1e9:,.1f}"

    held = Section("", "What is in the photo folders")
    rows = []
    for label, key, folder in (("users/", "users", "user_photos"), ("originals/", "originals", "originals")):
        if key not in records:
            held.note(f"{label} not counted: there is no {folder} folder.")
            continue
        found = records[key]
        groups = ({user_of(p) for p in found} if key == "users"
                  else {p.split("/")[0] for p in found if "/" in p})
        rows.append([label, f"{len(found):,}", f"{len(photos[key]):,}", size(folder, found),
                     f"{len(groups):,} " + ("users" if key == "users" else "site folders")])
    tops = {p.split("/")[0] for p in derivatives if "/" in p}
    rows.append(["derivatives/", f"{len(derivatives):,}", f"{len(images):,}",
                 f"{sum(derivatives.values()) / 1e9:,.1f}", f"{len(tops):,} site folders"])
    held.table("Folders", ["Folder", "Files", "Photos or images", "GB", "In"], rows)
    held.table("Photos with each kind of metadata", ["Folder", "Photos", "Author", "Title", "Subject", "Date",
                                                     "Author, title and subject"],
               [[f"{k}/", f"{len(found):,}",
                 *[f"{sum(bool(r['meta'][f]) for r in found.values()):,}"
                   for f in ("author", "title", "subject", "date")],
                 f"{sum(all(r['meta'][f] for f in ('author', 'title', 'subject')) for r in found.values()):,}"]
                for k, found in photos.items()])

    matched = Section("", "What matched")
    rows = []
    for key, found in photos.items():
        metas = [r["meta"] for r in found.values()]
        for label, field, good in (
                ("author is in the list", "author", lambda m: author_known(m["author"], authors)),
                ("title names a site", "title", lambda m: m["title"] in names),
                ("subject is in the list", "subject", lambda m: subject_label(m["subject"]))):
            have = [m for m in metas if m[field]]
            rows.append([f"{key}/ photos whose {label}", *of(sum(bool(good(m)) for m in have), len(have))])
    if originals:
        folders = [SITE_FOLDER.match(f) for f in {p.split("/")[0] for p in records["originals"] if "/" in p}]
        rows.append(["originals/ site folders naming a site",
                     *of(sum(bool(m) and m.group(4).strip() in names for m in folders), len(folders))])
        pairs, missing, _ = match_originals(records["originals"], derivatives)
        made = len(set(pairs.values()))
        rows.append(["originals/ images with a derivative", *of(made, made + len(missing))])
    matched.table("Photos and folders", ["What", "Matched", "Out of", "Percent"], rows)

    exact = {r["name"] for r in sites if not blank(r["name"])}
    rows = [[f"{table}: Site_Name is in tblSite",
             *of(sum(n for v, n in values if v in exact), sum(n for v, n in values if not blank(v)))]
            for table, values in references.items()]
    rows.append(["Sites with a village", *of(sum(not blank(r["village"]) for r in sites), len(sites))])
    known = {v for _, v in villages if not blank(v)}
    rows.append(["Villages with a site", *of(len(known & {r["village"] for r in sites}), len(known))])
    pictured = {folder for _, folder, _ in pipeline_view(derivatives)}
    pictured = {m.group(4).strip() if (m := SITE_FOLDER.match(f)) else f.split("/")[-1].strip()
                for f in pictured}
    rows.append(["Sites with images in derivatives/",
                 *of(sum(str(r["name"] or "").strip() in pictured for r in sites), len(sites))])
    matched.table("Database", ["What", "Matched", "Out of", "Percent"], rows)

    def used(field):
        return {k: Counter(r["meta"][field] for r in found.values()) for k, found in
                (("users", users), ("originals", originals))}

    def by_use(counts):
        values = {v for c in counts.values() for v in c if v}
        return sorted(values, key=lambda v: (-sum(c[v] for c in counts.values()), v))

    def numbers(value, counts):
        return [f"{c[value]:,}" for c in counts.values()]

    who = Section("", "Authors, subjects and sites in use")
    counts = used("author")
    values = by_use(counts)
    listed = [[v, *numbers(v, counts), "yes" if author_known(v, authors) else "no"] for v in values]
    listed += [[" ".join(full.split()), "0", "0", "yes"] for key, full in authors.items()
               if not any(author_known(v, {key: full}) for v in values)]
    listed.sort(key=lambda row: (row[0].casefold(), row[0]))
    if any(c[""] for c in counts.values()):
        listed.append(["(no author)", *numbers("", counts), ""])
    who.table("Authors", ["Author, as written", "users/", "originals/", "In list"], listed)
    counts = used("subject")
    types = Counter(parts[1] for _, _, parts in pipeline_view(derivatives) if len(parts) > 2)
    rows = [[v, *numbers(v, counts), f"{types.pop(v, 0):,}", "yes" if subject_label(v) else "no"]
            for v in by_use(counts)]
    rows += [[v, "0", "0", f"{n:,}", "yes" if subject_label(v) else "no"] for v, n in sorted(types.items())]
    if any(c[""] for c in counts.values()):
        rows.append(["(no subject)", *numbers("", counts), "", ""])
    who.table("Subjects", ["Subject", "users/", "originals/", "derivatives/ folder", "In the list"], rows)
    counts = used("title")
    folders = Counter()
    for _, folder, _ in pipeline_view(derivatives):
        match = SITE_FOLDER.match(folder)
        folders[match.group(4).strip() if match else folder.split("/")[-1].strip()] += 1
    rows = [[v, *numbers(v, counts), f"{folders[v]:,}"] for v in sorted(names)
            if folders[v] or any(c[v] for c in counts.values())]
    who.table("Sites with photos", ["Site_Name", "users/ (by title)", "originals/ (by title)",
                                    "derivatives/ (by folder)"], rows)
    shown = {row[0] for row in rows}
    who.table("Sites without photos", ["Site_Name"], [[v] for v in sorted(names) if v not in shown])
    return [held, matched, who]


# ---------------------------------------------------------------- the checks

def check_agreement(sites, originals_dir):
    """
    The database against the folders of originals/, name for name: nothing is
    trimmed, re-cased or otherwise made to fit.
    """
    s = Section(1, "Agreement between database and photo folders")
    subjects = [label for label, _ in IMAGE_TYPES if label not in ("Misc", "Artifacts")] + ["Map"]
    dates = defaultdict(set)        # Site_Name, exactly as stored -> its Site_Date
    for r in sites:
        if not blank(r["name"]):
            dates[r["name"]].add(str(day_of(r["date"]) or "none"))

    def folders(path):
        return sorted(e.name for e in os.scandir(path) if e.is_dir() and not e.name.startswith("."))

    tops, types, deeper, loose = [], [], [], []
    for top in folders(originals_dir):
        if top.lower().startswith("old-"):
            continue
        match = re.fullmatch(r"([0-9]{4})_([0-9]{2})_([0-9]{2}) (.+)", top)
        name = match.group(4) if match else None
        if not match:
            tops.append([top, "not 'YYYY_MM_DD Site_Name'", ""])
        elif name not in dates:
            tops.append([top, "no site of exactly this name", closest(name, sorted(dates))])
        elif "-".join(match.groups()[:3]) not in dates[name]:
            tops.append([top, "date is not the Site_Date", ", ".join(sorted(dates[name]))])
        site = originals_dir / top
        files = sum(e.is_file() and not e.name.startswith(".") for e in os.scandir(site))
        if files:
            loose.append([top, f"{files:,}"])
        for sub in folders(site):
            if sub not in subjects:
                types.append([top, sub])
            deeper += [[top, f"{sub}/{below}"] for below in folders(site / sub)]

    untidy = [[str(r["no"]), repr(r["name"])] for r in sites if not blank(r["name"]) and (
        r["name"] != " ".join(r["name"].split()) or r["name"] != nfc(r["name"])
        or re.search(r'[\\/:*?"<>|]', r["name"]))]
    stored = [os.path.relpath(os.path.join(folder, name), originals_dir)
              for folder, dirs, files in os.walk(originals_dir) for name in dirs + files
              if name != nfc(name)]

    for what, headers, rows in (
            ("Site folders that do not match a site", ["Folder", "Why", "Perhaps / Site_Date"], tops),
            ("Type folders not in the list", ["Site folder", "Type folder"], types),
            ("Folders inside a type folder", ["Site folder", "Folder"], deeper),
            ("Site folders with files outside a type folder", ["Site folder", "Files"], loose),
            ("Site names a folder cannot match exactly", ["Record_No", "Site_Name"], untidy),
            ("File or folder names not in standard Unicode form", ["Path"], [[p] for p in stored])):
        s.count(what, len(rows))
        s.table(what, headers, rows)
    s.note("Names must be the same, character for character. Type folders: " + ", ".join(subjects) + ".")
    return s


def check_references(sites, references):
    s = Section(1, "Site names used in other tables")
    known = sorted({r["name"] for r in sites if not blank(r["name"])})
    exact = set(known)
    overview, unmatched, total_rows, total_names = [], [], 0, set()
    for table, values in references.items():
        missing = [(v, n) for v, n in values if not blank(v) and v not in exact]
        overview.append([table, f"{sum(n for _, n in values):,}",
                         f"{sum(n for v, n in values if blank(v)):,}", f"{sum(n for _, n in missing):,}"])
        total_rows += sum(n for _, n in missing)
        total_names.update(v for v, _ in missing)
        for value, n in sorted(missing, key=lambda x: (-x[1], x[0])):
            unmatched.append([table, value, f"{n:,}", closest(value, known)])
    s.count("Site_Name values not in tblSite", len(total_names))
    s.count("Records using site names not in tblSite", total_rows)
    s.table("Tables checked", ["Table", "Rows", "Blank Site_Name", "Rows not matching"], overview)
    s.table("Values not in tblSite", ["Table", "Site_Name", "Rows", "Perhaps"], unmatched)
    s.note("A match must be exact. Columns called Site, which mostly hold short codes, "
           "are not checked.")
    return s


def check_villages(sites, villages):
    s = Section(2, "Village names")
    known = sorted({v for _, v in villages if not blank(v)})
    used = {r["village"] for r in sites if not blank(r["village"])}
    unused = [v for v in known if v not in used]
    no_village = [str(r["name"]) for r in sites if blank(r["village"])]
    s.count("Villages in tblVillage with no site", len(unused))
    s.count("Sites with no village", len(no_village))
    s.names("Sites with no village", no_village)
    s.names("In tblVillage but used by no site", unused)
    return s


def suggested_folder(name, by_name, dated):
    """A 'date site' name for a folder that is not named that way, and where it came from."""
    note = ""
    if name not in by_name:
        name = closest(name, sorted(by_name))
        if not name:
            return "", "no site of that name"
        note = "; spelling changed, please check"
    if dated.get(name):
        return " or ".join(sorted(dated[name])), "folder already there" + note
    days = sorted({day_of(r["date"]) for r in by_name[name] if day_of(r["date"])})
    if not days:
        return "", "no Site_Date" + note
    return " or ".join(f"{day:%Y_%m_%d} {name}" for day in days), "Site_Date" + note


def check_folders(sites, derivatives, originals):
    s = Section(3, "Image folders and sites")
    images = Counter(folder for _, folder, _ in pipeline_view(derivatives))
    by_name = defaultdict(list)
    for r in sites:
        if not blank(r["name"]):
            by_name[r["name"].strip()].append(r)
    dated = defaultdict(set)            # site name -> its 'date site' folders in originals/
    for path in originals:
        match = SITE_FOLDER.match(path.split("/")[0])
        if match and "/" in path:
            dated[match.group(4).strip()].add(path.split("/")[0])

    bad_name, no_site, pictured = [], [], set()
    for folder, n in sorted(images.items()):
        match = SITE_FOLDER.match(folder)
        if match:
            name = match.group(4).strip()
        else:
            name = folder.split("/")[-1].strip()
            bad_name.append([folder, f"{n:,}", *suggested_folder(name, by_name, dated)])
        if name not in by_name:
            no_site.append([folder, f"{n:,}", closest(name, sorted(by_name))])
            continue
        pictured.add(name)
    unpictured = [str(r["name"]) for r in sites if str(r["name"] or "").strip() not in pictured]
    unreadable = [[r["no"], str(r["name"]), str(r["date"] or "")] for r in sites if not day_of(r["date"])]

    s.count("Folders naming no site", len(no_site))
    s.count("Folders not named 'date site'", len(bad_name))
    s.count("Sites with no images", len(unpictured))
    s.count("Sites with no readable Site_Date", len(unreadable))
    s.note("Folders in derivatives/. The catalog matches them to sites by name alone.")
    s.table("Folders naming no site (images not shown)", ["Folder", "Images", "Perhaps"], no_site)
    s.table("Folders not named 'date site'", ["Folder", "Images", "Suggested name", "From"], bad_name)
    s.table("Sites with no readable Site_Date", ["Record_No", "Site_Name", "Site_Date"], unreadable)
    s.names("Sites with no images", unpictured)
    return s


def check_unique(sites, villages):
    s = Section(4, "Names that should be unique")

    def grouped(rows, key):
        groups = defaultdict(list)
        for number, value in rows:
            if not blank(value):
                groups[key(value)].append((number, value))
        return [g for _, g in sorted(groups.items()) if len(g) > 1]

    def listed(groups):
        return [[" / ".join(sorted({v for _, v in g})), ", ".join(str(n) for n, _ in g)]
                for g in groups]

    for title, rows in (("tblSite.Site_Name", [(r["no"], r["name"]) for r in sites]),
                        ("tblSite.Site_Short", [(r["no"], r["short"]) for r in sites]),
                        ("tblVillage.Village_Name", villages)):
        same = listed(grouped(rows, str))
        alike = listed(g for g in grouped(rows, plain_name) if len({v for _, v in g}) > 1)
        s.count(f"Repeated {title}", len(same))
        s.count(f"Look-alike {title}", len(alike))
        s.table(f"Repeated {title}", ["Value", "Record_No"], same)
        s.table(f"Look-alike {title}", ["Values", "Record_No"], alike)
    for column, key in (("Site_Name", "name"), ("Site_Short", "short")):
        empty = [f"{r['no']} {r['name'] or ''}".strip() for r in sites if blank(r[key])]
        s.count(f"Sites with no {column}", len(empty))
        s.names(f"Sites with no {column} (Record_No, name)", empty)
    s.note("Repeated values are identical. Look-alike values differ only in case, spaces or "
           "punctuation: they are different names, and one may be a misspelling.")
    return s


def check_types(derivatives, photo_list, list_problem):
    s = Section(5, "Image type folders")
    loose, folders = Counter(), defaultdict(list)
    for path, folder, parts in pipeline_view(derivatives):
        if len(parts) > 2:
            folders[parts[1]].append(path)
        else:
            loose[folder] += 1
    extra = sum(1 for p in derivatives if is_image(p) and p.startswith("extra_maps/"))

    # reload_sites_core.sh lists a bag shot once if a site has it in two folders
    def identity(path):
        parts = path.split("/")
        match = SITE_FOLDER.match(parts[0])
        site = parts[1] if parts[0] == "missing_site_name" else match.group(4) if match else parts[0]
        return site.strip(), parts[-1], derivatives[path]

    bag_shots = {identity(p) for p, t in (photo_list or {}).items()
                 if t == "Studio_bag_shot" and p in derivatives}

    def kind_of(path):
        if path not in photo_list and identity(path) in bag_shots:
            return "copy"
        return photo_list.get(path)

    rows, unseen = [], 0
    for name, paths in sorted(folders.items()):
        if photo_list is None:
            effect = "unknown"
            shown = 0
        else:
            types = Counter(kind_of(p) for p in paths)
            shown = sum(n for t, n in types.items() if t in SHOWN_TYPES or t == "copy")
            parts = []
            for kind, n in types.most_common():
                if kind == "copy":
                    parts.append(f"{n:,} copies of bag shots shown once")
                elif kind is None:
                    parts.append(f"{n:,} not loaded")
                elif kind in SHOWN_TYPES:
                    parts.append(f"{n:,} shown as {kind.replace('_', ' ')}")
                else:
                    parts.append(f"{n:,} loaded as {kind.replace('_', ' ')}, not shown")
            effect = "; ".join(parts)
            unseen += len(paths) - shown
        if name not in CATALOG_FOLDERS:
            rows.append([name, f"{len(paths):,}", effect])
        elif photo_list is not None and shown < len(paths):
            rows.append([name + " (in list)", f"{len(paths):,}", effect])

    s.count("Folder names not in IMAGE_TYPES", sum(1 for r in rows if not r[0].endswith("(in list)")))
    if photo_list is not None:
        s.count("Images in type folders that the catalog does not show", unseen)
    s.count("Images with no type folder", sum(loose.values()))
    s.note("Expected: " + ", ".join(CATALOG_FOLDERS) + ".")
    if list_problem:
        s.note(list_problem)
    s.table("Folders not in the list, or with images not shown",
            ["Folder", "Images", "What the pipeline does"], rows)
    s.table("Images directly in a site folder", ["Site folder", "Images"],
            [[k, f"{n:,}"] for k, n in sorted(loose.items())])
    s.note(f"Skipped on purpose: {extra:,} images in extra_maps/.")
    return s


def picture_data(data):
    """A JPEG without its metadata segments; anything else as it is."""
    if data[:2] != b"\xff\xd8":
        return data
    kept, i = [data[:2]], 2
    while i + 4 <= len(data) and data[i] == 0xFF and data[i + 1] != 0xDA:
        end = i + 2 + int.from_bytes(data[i + 2:i + 4], "big")
        if not (0xE0 <= data[i + 1] <= 0xEF or data[i + 1] == 0xFE):      # APPn, comment
            kept.append(data[i:end])
        i = end
    return b"".join(kept) + data[i:]


def identical_files(wanted, others, root, on_disk):
    """
    {path in wanted: [paths in others with the same picture]}. Both are
    {path: size}. Metadata is not compared: a photo that was moved because it
    was re-tagged is still the same picture.
    """
    def digest(path):
        try:
            with open(os.path.join(root, on_disk.get(path, path)), "rb") as f:
                return hashlib.md5(picture_data(f.read())).hexdigest()
        except OSError:
            return None

    found = defaultdict(list)
    for path, size in others.items() if any(wanted.values()) else ():
        if size:
            found[digest(path)].append(path)
    found.pop(None, None)
    return {path: sorted(found.get(digest(path), ())) if size else [] for path, size in wanted.items()}


def match_originals(originals, derivatives):
    """
    Pairs the two trees by path: {derivative: its original}, the originals with
    no derivative, and the originals that are not images.
    """
    matched, missing, other = {}, [], []
    for path in originals:
        if not is_image(path):
            other.append(path)
            continue
        stem, suffix = os.path.splitext(path)
        wanted = [path] + ([stem + ".jpg"] if suffix.lower() in MADE_AS_JPG else [])
        found = [p for p in wanted if p in derivatives]
        matched.update((p, path) for p in found)
        if not found:
            missing.append(path)
    return matched, missing, other


def check_trees(originals, derivatives, hidden, old_derivatives, root, on_disk):
    s = Section(6, "originals/ and derivatives/")
    matched, missing, other = match_originals(originals, derivatives)
    orphans = {p: size for p, size in derivatives.items() if p not in matched and is_image(p)}

    # Names prove nothing (cameras reuse them), so compare contents
    # a twin in extra_maps/ does not count: the catalog never shows that folder
    here = identical_files(orphans, {p: derivatives[p] for p in matched if not p.startswith("extra_maps/")},
                           root, on_disk)
    unfound = {p: size for p, size in orphans.items() if not here[p]}
    in_old = identical_files(unfound, old_derivatives, root, on_disk)

    empty = [["originals", p] for p, size in originals.items() if size == 0]
    empty += [["derivatives", p] for p, size in derivatives.items() if size == 0]

    moved = {p: copies for p, copies in here.items() if copies}     # the leftover copies
    elsewhere = sum(all(c.split("/")[0] != p.split("/")[0] for c in copies) for p, copies in moved.items())
    nowhere = [p for p in unfound if not in_old[p]]
    s.count("Zero-length files", len(empty))
    s.count("Originals with no derivative", len(missing))
    s.count("Leftover copies in derivatives/", len(moved))
    s.count("Derivatives whose original is only under Old-", len(unfound) - len(nowhere))
    s.count("Derivatives with no matching original", len(nowhere))
    s.count("Files in originals/ that are not images", len(other))
    s.count("Hidden files (not .DS_Store)", sum(len(h) for h in hidden.values()))
    s.note(f"originals/ has {len(originals):,} files and derivatives/ has {len(derivatives):,}. "
           "A .pdf or .tif original counts as matched by a .jpg derivative.")
    s.table("Zero-length files", ["Tree", "File"], empty)
    s.table("Originals with no derivative", ["File"], [[p] for p in missing])
    s.note("A derivative with no original at the same path is compared, by content, with those "
           "that have one. A leftover copy is identical to one of them: the photo was moved or its "
           "folder renamed. No matching original means no identical copy: the original is gone, or "
           "has changed since. The pipeline moves both kinds to derivatives-removed/.")
    s.table("Derivatives with no matching original", ["Site folder", "File"],
            [p.split("/", 1) if "/" in p else ["(top level)", p] for p in nowhere])
    s.table("Leftover copies", ["What", "Count"], [
        ["Files", f"{len(moved):,}"],
        ["Folders they are in", f"{len({os.path.dirname(p) for p in moved}):,}"],
        ["Site folders", f"{len({p.split('/')[0] for p in moved}):,}"],
        ["Files whose photo is now under another site folder", f"{elsewhere:,}"]] if moved else [])
    s.table("Files in originals/ that are not images", ["File"], [[p] for p in other])
    s.table("Hidden files", ["Tree", "File"],
            [[tree, p] for tree, paths in hidden.items() for p in paths])
    return s


def check_workarounds(trees):
    s = Section(7, "Folder workarounds in the pipeline")
    rules = [(re.compile(pattern), label, effect) for pattern, label, effect in WORKAROUNDS]
    images = {tree: [p for p in files if is_image(p)] for tree, files in trees.items()}

    counts = {label: Counter() for _, label, _ in rules}
    folders = defaultdict(set)          # folder below a tree -> trees it is in
    for tree, paths in images.items():
        for path in paths:
            folder = os.path.dirname(path) + "/"
            for pattern, label, _ in rules:
                if pattern.search(folder):
                    counts[label][tree] += 1
                    folders[folder.rstrip("/")].add(tree)

    # which folders to rename, by site
    by_site = defaultdict(list)
    for folder, found in sorted(folders.items()):
        site, _, below = folder.partition("/")
        if below and site not in ("missing_site_name", "extra_maps"):
            by_site[(site, ", ".join(sorted(found)))].append(below)

    derivatives = images["derivatives"]
    # missing_site_name/: where do these images belong?
    dated = defaultdict(set)            # site name -> dated folders
    names = defaultdict(set)            # dated folder -> file names
    for paths in images.values():
        for path in paths:
            top = path.split("/")[0]
            match = SITE_FOLDER.match(top)
            if match:
                dated[match.group(4).strip()].add(top)
                names[top].add(os.path.basename(path).lower())
    homeless = defaultdict(list)
    for path in derivatives:
        if path.startswith("missing_site_name/") and path.count("/") > 1:
            homeless[path.split("/")[1]].append(os.path.basename(path).lower())
    homes = []
    for site, files in sorted(homeless.items()):
        there = sorted(dated.get(site, ()))
        known = set().union(*[names[f] for f in there])
        homes.append([site, f"{len(files):,}", ", ".join(there) or "none found",
                      f"{sum(f in known for f in files):,}"])

    s.count("Folders that rely on a workaround", len(folders))
    s.count("Images under missing_site_name/", sum(len(f) for f in homeless.values()))
    s.note("reload_sites_core.sh rewrites or skips these names. Each one should be fixed in "
           "originals/; the pipeline then remakes the derivatives and moves the old copies aside. "
           "Do not rebuild with --clean unless originals/ is complete.")
    s.table("Workarounds in use (images affected)",
            ["Folder", "originals", "derivatives", "What the pipeline does"],
            [[label, f"{counts[label]['originals']:,}", f"{counts[label]['derivatives']:,}", effect]
             for _, label, effect in rules])
    s.table("missing_site_name/: where the images seem to belong",
            ["Site", "Images", "Dated folder for the site", "Same file name there"], homes)
    s.note("Where the same file name count is short, those images may exist nowhere else: "
           "move them, do not delete them.")
    s.table("Folders to rename or remove, by site", ["Site folder", "In", "Folders"],
            [[site, found, ", ".join(below)] for (site, found), below in sorted(by_site.items())])
    return s


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("photo_dir", type=Path)
    parser.add_argument("--photo-list", type=Path)
    parser.add_argument("--out", type=Path, default=Path("reports"))
    parser.add_argument("--publish", help="rclone path of a folder to copy the report to")
    args = parser.parse_args()
    conn_string = os.environ.get("CONNECT_STRING")
    if not conn_string:
        sys.exit("ERROR: set CONNECT_STRING")

    sites, set_aside, villages, references = read_database(conn_string)
    sections = [check_references(sites, references), check_villages(sites, villages)]
    header = ["MMAP site photo and database review",
              f"Run: {datetime.now():%Y-%m-%d %H:%M}",
              f"Photo folders: {args.photo_dir}",
              f"Sites checked: {len(sites)} ({set_aside} tablet records not accepted are left out)"]

    trees, hidden, overview = {}, {}, []
    absent = [n for n in ("originals", "derivatives") if not (args.photo_dir / n).is_dir()]
    if absent:
        header.append(f"NOT CHECKED: folder agreement, images, image types, originals against "
                      f"derivatives and workarounds. No {' or '.join(absent)} folder.")
        sections.append(check_unique(sites, villages))
    else:
        ignored, on_disk, old_derivatives = [], {}, {}
        for name in ("originals", "derivatives"):
            files, unseen = read_tree(args.photo_dir / name,
                                      on_disk if name == "derivatives" else None)
            if name == "derivatives":       # only to explain where other copies came from
                old_derivatives = {p: size for p, size in files.items() if in_old_folder(p)}
            trees[name] = {p: size for p, size in files.items() if not in_old_folder(p)}
            hidden[name] = [p for p in unseen if not in_old_folder(p)]
            ignored.append(f"{len(files) - len(trees[name]):,} in {name}/")
        header.append(f"Old- folders are ignored: {' and '.join(ignored)}.")
        photo_list, problem = None, ""
        if args.photo_list and args.photo_list.is_file():
            photo_list = read_photo_list(args.photo_list)
            written = datetime.fromtimestamp(args.photo_list.stat().st_mtime)
            problem = f"What the pipeline does is taken from {args.photo_list.name}, written {written:%Y-%m-%d %H:%M}."
        else:
            problem = "No photo list, so what the pipeline does with each folder is unknown."
        sections += [check_folders(sites, trees["derivatives"], trees["originals"]),
                     check_unique(sites, villages),
                     check_types(trees["derivatives"], photo_list, problem),
                     check_trees(trees["originals"], trees["derivatives"], hidden, old_derivatives,
                                 args.photo_dir / "derivatives", on_disk),
                     check_workarounds(trees)]
        import nightly_photos
        authors = nightly_photos.tomllib.loads(nightly_photos.AUTHORS_FILE.read_text(encoding="utf-8"))
        overview = inventory(args.photo_dir, sites, villages, references,
                             photo_records(args.photo_dir, sites), trees["derivatives"], authors)

    if (args.photo_dir / "originals").is_dir():
        sections.insert(0, check_agreement(sites, args.photo_dir / "originals"))
    for number, s in enumerate(sections, 1):
        s.number = number

    written = write_reports(args.out, "site_photo_and_database_review", header, sections, overview)
    for row in summary_rows(sections):
        print(f"{row[0]}  {row[2]:>7}  {row[1]}")
    print(f"written: {' and '.join(map(str, written))}")
    if args.publish:
        try:
            publish(written, args.publish)
        except RuntimeError as error:
            sys.exit(f"ERROR: {error}")
        print(f"copied to {args.publish}")


if __name__ == "__main__":
    main()

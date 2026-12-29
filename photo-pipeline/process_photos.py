#!/usr/bin/env python3
"""
process_photos.py - file photographers' photos into the originals tree.

    python3 process_photos.py INPUT_DIR ORIGINALS_DIR [--dry-run]

INPUT_DIR holds one folder per photographer. Each new photo is copied to
ORIGINALS_DIR/YYYY_MM_DD Site_Name/Subject/ and its blank metadata fields are
filled in. Values already in a photo are kept, except a title that names no site
recorded that day when the right site can be found. Input files are never
changed. What was filled in or replaced is printed to STDOUT.
"""
import argparse
import csv
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
MMAP_SOLR = HERE.parent / "mmap-solr"
sys.path.insert(0, str(MMAP_SOLR / "pipeline"))

# name matching is shared with the tablet loader
from load_tablet_sites import coordinates, metres, plain_name, siblings, similar  # noqa: E402
from names_to_toml import read_names  # noqa: E402
from subject import classify_subject  # noqa: E402

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".heic",
                  ".cr2", ".cr3", ".nef", ".arw", ".dng"}
GPS_WITHIN_METRES = 300
MANIFEST = ".processed.tsv"
UNKNOWN_SITE = "Unknown site"
TYPO_SIMILARITY = 0.75
TYPO_MARGIN = 0.05      # the best typo match must beat the next by this much
# words too common in site names to identify one
COMMON_WORDS = {"ban", "tham", "pha", "that", "vat", "wat", "huay", "hai"}

# the first tag with a value is the existing value; blank ones are filled
AUTHOR_TAGS = ("IFD0:Artist", "IFD0:XPAuthor", "XMP-dc:Creator")
TITLE_TAGS = ("IFD0:XPTitle", "XMP-dc:Title", "IFD0:ImageDescription")
SUBJECT_TAGS = ("IFD0:XPSubject",)
DATE_TAGS = ("ExifIFD:DateTimeOriginal",)

# folder names for Subject, as used in the existing photo collection
SUBJECT_FOLDERS = (
    "General view", "Feature", "Action-process", "Artifacts on site",
    "Miscellaneous", "People", "Environment", "Speleothem", "Lab views",
    "Studio Bag shot", "Studio Artifacts shot", "Cave", "Panorama",
)
SUBJECT_ALIASES = {"artifact": "Artifacts on site", "misc": "Miscellaneous"}


def read_metadata(paths):
    tags = AUTHOR_TAGS + TITLE_TAGS + SUBJECT_TAGS + DATE_TAGS
    args = ["-j", "-n", "-G1", "-charset", "filename=utf8",
            "-Composite:GPSLatitude", "-Composite:GPSLongitude"]
    args += [f"-{t}" for t in tags]
    run = subprocess.run(["exiftool", "-@", "-"], capture_output=True, text=True,
                         input="\n".join(args + [str(p) for p in paths]))
    if not run.stdout:
        sys.exit(f"ERROR: exiftool failed\n{run.stderr}")
    return {Path(m["SourceFile"]): m for m in json.loads(run.stdout)}


def text_of(value):
    if isinstance(value, list):
        value = "; ".join(str(v) for v in value)
    return "" if value is None else str(value).strip()


def existing(meta, tags):
    for tag in tags:
        if text_of(meta.get(tag)):
            return text_of(meta[tag])
    return ""


def date_from_name(name):
    m = re.search(r"(20\d{2})(\d{2})(\d{2})[_-]?(\d{2})(\d{2})(\d{2})", name)
    if not m:
        return None
    try:
        return datetime(*map(int, m.groups()))
    except ValueError:
        return None


def taken_at(meta, path):
    """(date and time, where it came from); (None, None) if neither has it."""
    text = existing(meta, DATE_TAGS)
    try:
        return datetime.strptime(text[:19], "%Y:%m:%d %H:%M:%S"), "EXIF"
    except ValueError:
        when = date_from_name(path.name)
        return when, ("file name" if when else None)


def connect_string(given):
    if given:
        return given
    if os.environ.get("CONNECT_STRING"):
        return os.environ["CONNECT_STRING"]
    local = MMAP_SOLR / "update_mmap.local"
    if local.exists():
        out = subprocess.run(["bash", "-c", '. "$1"; printf %s "$CONNECT_STRING"', "-", str(local)],
                             capture_output=True, text=True).stdout
        if out:
            return out
    sys.exit("ERROR: no database. Set CONNECT_STRING or use --connect.")


def read_sites(conn_string):
    """{date: [site, ...]} from tblSite, without the rows marked invalid."""
    try:
        import psycopg
    except ImportError:
        import psycopg2 as psycopg
    conn = psycopg.connect(conn_string)
    cur = conn.cursor()
    cur.execute("SET TRANSACTION READ ONLY")
    cur.execute('SELECT "Site_Name", "Site_Date", "Point_Y", "Point_X", "Photo", '
                '(SELECT v."Village_Name" FROM "tblVillage" v WHERE v."Location_ID" = s."Village_ID") '
                'FROM "tblSite" s '
                'WHERE coalesce("Load_Status", \'\') <> \'invalid\' ORDER BY "Record_No"')
    rows = cur.fetchall()
    conn.close()
    return index_sites(rows)


def index_sites(rows):
    sites = defaultdict(list)
    for name, date, lat, lon, photo, village in rows:
        m = re.match(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", str(date or ""))
        name = (name or "").strip()
        if not m or not name:
            continue
        form = re.search(r"siteform_(\d{14})", photo or "")
        sites["%04d-%02d-%02d" % tuple(map(int, m.groups()))].append({
            "name": name,
            "village": (village or "").strip(),
            "where": coordinates({"Point_Y": lat, "Point_X": lon}),
            "form_time": date_from_name(form[1]) if form else None,
        })
    return sites


def match_name(title, day_sites):
    """The site of that day that the title names, allowing small typos."""
    wanted = plain_name(title)
    for site in day_sites:
        if plain_name(site["name"]) == wanted:
            return site["name"]
    close = [s["name"] for s in day_sites
             if similar(wanted, plain_name(s["name"])) and not siblings(title, s["name"])]
    if not close:
        return None
    return max(close, key=lambda n: difflib.SequenceMatcher(None, wanted, plain_name(n)).ratio())


def name_variants(title, day_sites):
    """Sites whose names hold all the words of the title, and more:
    "Tham Sua" for "Tham Pha Sua", "Tham Khong" for "Tham Khong 1", 2 and 3."""
    words = plain_words(title)
    if len(words) < 2 or not set(words) - COMMON_WORDS:
        return []
    found = []
    for site in day_sites:
        rest = iter(plain_words(site["name"]))
        if all(word in rest for word in words):     # in the same order
            found.append(site)
    return found


def plain_words(name):
    return re.findall(r"\d+|[^\W\d_]+", name.lower())


def choose_among(candidates, what, when, here):
    """(site name, how) for one of the sites a title may mean, else None."""
    def away(site):
        distance = metres(here, site["where"])
        return f", GPS {distance:.0f} m away" if distance != float("inf") else ""

    if len(candidates) == 1:
        site = candidates[0]
        return site["name"], f"only site that day {what}{away(site)}"
    if here:
        site = min(candidates, key=lambda s: metres(here, s["where"]))
        if metres(here, site["where"]) <= GPS_WITHIN_METRES:
            return site["name"], f"CHECK: {len(candidates)} sites {what}, chosen by GPS{away(site)}"
    timed = [s for s in candidates if s["form_time"]]
    if timed:
        site = min(timed, key=lambda s: abs(s["form_time"] - when))
        return site["name"], f"CHECK: {len(candidates)} sites {what}, chosen by time{away(site)}"
    return None


def resolve_title(title, day_sites, when, here):
    """(site name, how) for a title that names no site of that day, else None."""
    variants = name_variants(title, day_sites)
    if variants:
        return choose_among(variants, "with these words in the name", when, here)
    village = [s for s in day_sites
               if similar(plain_name(title), plain_name(s["village"]))
               and not siblings(title, s["village"])]
    if village:
        return choose_among(village, "in the village", when, here)
    if here and day_sites:
        distance, name = min((metres(here, s["where"]), s["name"]) for s in day_sites)
        if distance <= GPS_WITHIN_METRES:
            return name, f"GPS, {distance:.0f} m from the site"
    wanted = plain_name(title)
    scored = sorted(((difflib.SequenceMatcher(None, wanted, plain_name(s["name"])).ratio(), s["name"])
                     for s in day_sites if not siblings(title, s["name"])), reverse=True)
    if scored and scored[0][0] >= TYPO_SIMILARITY:
        if len(scored) == 1 or scored[0][0] - scored[1][0] >= TYPO_MARGIN:
            return scored[0][1], "CHECK: similar spelling"
    return None


def find_site(day_sites, when, here):
    """(site name or None, how it was chosen) for a photo without a title."""
    if not day_sites:
        return None, "no site recorded that day"
    if len({s["name"] for s in day_sites}) == 1:
        return day_sites[0]["name"], "only site that day"
    if here:
        near = [(metres(here, s["where"]), s["name"]) for s in day_sites]
        distance, name = min(near)
        if distance <= GPS_WITHIN_METRES:
            return name, f"GPS, {distance:.0f} m from the site"
    timed = [s for s in day_sites if s["form_time"]]
    if timed:
        site = min(timed, key=lambda s: abs(s["form_time"] - when))
        minutes = abs(site["form_time"] - when).total_seconds() / 60
        return site["name"], f"CHECK: guessed from time, {minutes:.0f} min from the site form"
    return None, "several sites that day, no way to choose"


def subject_folder(subject):
    wanted = plain_name(subject)
    if wanted in SUBJECT_ALIASES:
        return SUBJECT_ALIASES[wanted]
    known = {plain_name(f): f for f in SUBJECT_FOLDERS}
    close = difflib.get_close_matches(wanted, known, 1, 0.8)
    return known[close[0]] if close else subject


def safe_name(name):
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "-", name).strip(" .") or "Unnamed"


def plan_photo(path, meta, names, sites):
    """Decide what to fill in and where the photo goes. None if it has no date."""
    photographer = path.parts[0]
    when, date_source = taken_at(meta["meta"], path)
    if not when:
        return None
    m = meta["meta"]
    plan = {"when": when, "warnings": [], "write": {}, "fields": []}

    def field(label, tags, current, new, why):
        value = current or new
        for tag in tags:
            if value and not text_of(m.get(tag)):
                plan["write"][tag] = value
        if current:
            note = "kept" if all(text_of(m.get(t)) for t in tags) else "kept, copied to blank tags"
        else:
            note = f"added: {why}" if new else f"left blank: {why}"
        plan["fields"].append((label, current or "(blank)", value or "(blank)", note))
        return value

    author = existing(m, AUTHOR_TAGS)
    full_name = names.get(photographer.upper(), "")
    if not author and not full_name:
        plan["warnings"].append(f"no name for folder '{photographer}' in mmap-names.txt")
    field("Author", AUTHOR_TAGS, author, full_name,
          "names file" if full_name else "folder not in names file")

    day = f"{when:%Y-%m-%d}"
    day_sites = sites.get(day, [])
    title = existing(m, TITLE_TAGS)
    if title:
        site = match_name(title, day_sites)
        found = None if site else resolve_title(title, day_sites, when, m.get("here"))
        if found:
            # the one case where a value already in the photo is changed
            site, how = found
            plan["write"].update({tag: site for tag in TITLE_TAGS})
            plan["fields"].append(("Title", title, site, f"replaced: {how}"))
            plan["replaced"] = f"'{title}' -> '{site}' [{how}]"
        else:
            field("Title", TITLE_TAGS, title, "", "")
            if not site:
                site = title
                plan["warnings"].append(f"title '{title}' matches no site recorded on {day}")
    else:
        site, how = find_site(day_sites, when, m.get("here"))
        field("Title", TITLE_TAGS, "", site or "", how)
        if not site or how.startswith("CHECK"):
            plan["warnings"].append(f"title {how}" + (f": '{site}'" if site else ""))

    subject = existing(m, SUBJECT_TAGS)
    new_subject = "" if subject else classify_subject(path)
    subject = field("Subject", SUBJECT_TAGS, subject, new_subject, "subject stub")

    stamp = f"{when:%Y:%m:%d %H:%M:%S}"
    field("Date", DATE_TAGS, existing(m, DATE_TAGS), stamp if date_source == "file name" else "",
          "from file name")

    plan["folder"] = Path(f"{when:%Y_%m_%d} {safe_name(site or UNKNOWN_SITE)}",
                          safe_name(subject_folder(subject)))
    return plan


def file_hash(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read_manifest(path):
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {row[0]: row[1:] for row in csv.reader(f, delimiter="\t") if row}


def free_name(folder, name, taken):
    """A path in folder that neither exists nor has been claimed in this run."""
    stem, suffix = os.path.splitext(name)
    target, number = folder / name, 1
    while target.exists() or str(target).lower() in taken:
        number += 1
        target = folder / f"{stem}_{number}{suffix}"
    taken.add(str(target).lower())
    return target


def write_copy(source, target, tags):
    """Copy source to target and fill in tags; the target appears only if both work."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(f".partial-{target.name}")
    shutil.copy2(source, partial)
    try:
        if tags:
            args = ["-overwrite_original", "-m", "-n", "-charset", "filename=utf8"]
            args += [f"-{tag}={value}" for tag, value in tags.items()]
            run = subprocess.run(["exiftool", "-@", "-"], capture_output=True, text=True,
                                 input="\n".join(args + [str(partial)]))
            if run.returncode:
                raise RuntimeError(run.stderr.strip())
        os.rename(partial, target)
    finally:
        partial.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("input_dir", type=Path)
    parser.add_argument("originals_dir", type=Path)
    parser.add_argument("--names", type=Path, default=HERE / "mmap-names.txt")
    parser.add_argument("--connect", help="Postgres connection string")
    parser.add_argument("--dry-run", action="store_true", help="report, but write nothing")
    args = parser.parse_args()

    if not args.input_dir.is_dir():
        sys.exit(f"ERROR: no such folder: {args.input_dir}")
    names = read_names(args.names)
    sites = read_sites(connect_string(args.connect))

    photos, other = [], []
    for path in sorted(args.input_dir.rglob("*")):
        relative = path.relative_to(args.input_dir)
        if not path.is_file() or any(p.startswith(".") for p in relative.parts):
            continue
        ok = path.suffix.lower() in IMAGE_SUFFIXES and len(relative.parts) > 1
        (photos if ok else other).append(relative)

    manifest_path = args.originals_dir / MANIFEST
    done = read_manifest(manifest_path)
    counts, warnings, new = Counter(found=len(photos)), [], {}
    replaced = []
    for relative in photos:
        digest = file_hash(args.input_dir / relative)
        if digest in done:
            counts["already processed"] += 1
        elif digest in new:
            counts["duplicates"] += 1
            warnings.append(f"{relative}: same file as {new[digest]}, skipped")
        else:
            new[digest] = relative
    warnings += [f"{p}: not an image in a photographer's folder, skipped" for p in other]

    metadata = read_metadata([args.input_dir / p for p in new.values()]) if new else {}
    taken = set()
    for digest, relative in new.items():
        source = args.input_dir / relative
        meta = metadata[source]
        lat, lon = meta.get("Composite:GPSLatitude"), meta.get("Composite:GPSLongitude")
        meta["here"] = (lat, lon) if lat and lon else None
        plan = plan_photo(relative, {"meta": meta}, names, sites)
        if plan is None:
            counts["no date, skipped"] += 1
            warnings.append(f"{relative}: no date in EXIF or file name, skipped")
            continue
        target = free_name(args.originals_dir / plan["folder"], relative.name, taken)
        if not args.dry_run:
            try:
                write_copy(source, target, plan["write"])
            except (OSError, RuntimeError) as e:
                counts["FAILED"] += 1
                warnings.append(f"{relative}: FAILED: {e}")
                continue
            with open(manifest_path, "a", newline="", encoding="utf-8") as f:
                csv.writer(f, delimiter="\t").writerow(
                    [digest, str(relative), str(target.relative_to(args.originals_dir))])

        print(f"{relative} -> {target.relative_to(args.originals_dir)}")
        for label, before, after, note in plan["fields"]:
            print(f"  {label:8} {before}  ->  {after}   [{note}]")
            if note.startswith("added"):
                counts[f"{label} added"] += 1
        warnings += [f"{relative}: {w}" for w in plan["warnings"]]
        if "replaced" in plan:
            replaced.append(f"{relative}: {plan['replaced']}")
            counts["Title replaced"] += 1
        counts["processed"] += 1

    if replaced:
        print(f"\nTITLES REPLACED ({len(replaced)})")
        for line in replaced:
            print(f"  {line}")
    if warnings:
        print(f"\nWARNINGS ({len(warnings)})")
        for warning in warnings:
            print(f"  {warning}")
    print(("\nDRY RUN, nothing written. " if args.dry_run else "\n")
          + ", ".join(f"{k}: {v}" for k, v in counts.items()))
    return 1 if counts["FAILED"] else 0


if __name__ == "__main__":
    sys.exit(main())

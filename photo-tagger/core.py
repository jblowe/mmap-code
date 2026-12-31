"""Reading, matching and writing photo metadata. No user interface here."""
import csv
import difflib
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".heic"}
# made by earlier versions; never read back in
BACKUP_FOLDER = "originals_backup"
GPS_WITHIN_METRES = 300

# what photo-pipeline/process_photos.py uses, less the descriptions: they may hold
# text someone typed, so they are never written
TAGS = {
    "author": ("IFD0:Artist", "IFD0:XPAuthor", "XMP-dc:Creator"),
    "title": ("IFD0:XPTitle", "XMP-dc:Title"),
    "subject": ("IFD0:XPSubject",),
    "date": ("ExifIFD:DateTimeOriginal",),
    # what Windows shows as "Comments"
    "comment": ("IFD0:XPComment", "ExifIFD:UserComment"),
    # stars, 0 to 5; Windows also wants them as a percentage
    "rating": ("XMP-xmp:Rating", "IFD0:Rating", "IFD0:RatingPercent"),
}
PERCENT = (0, 1, 25, 50, 75, 99)     # what Windows writes for 0 to 5 stars
# read only: some photos have the site here and in no title
DESCRIPTIONS = ("IFD0:ImageDescription", "XMP-dc:Description")
# keywords ("Tags" in Windows): Macs show these, but not XPSubject
KEYWORDS = "XMP-dc:Subject"
SUBJECT_ALIASES = {"artifact": "artifactsonsite", "artifactonsite": "artifactsonsite",
                   "misc": "miscellaneous"}


def plain(text):
    """For comparing names: letters and digits only, any case."""
    return "".join(c for c in (text or "").casefold() if c.isalnum())


# --- site list ---------------------------------------------------------------

def parse_date(text):
    """'YYYY-MM-DD' from 2026/12/14, 2026-12-14 or 12/14/2026 ...; else None."""
    text = str(text or "").strip()
    m = re.match(r"(\d{4})[-/.:](\d{1,2})[-/.:](\d{1,2})", text)
    if m:
        year, month, day = map(int, m.groups())
    else:
        m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{2}|\d{4})\b", text)
        if not m:
            return None
        month, day, year = map(int, m.groups())
        if year < 100:
            year += 2000 if year < 70 else 1900
    try:
        return datetime(year, month, day).date().isoformat()
    except ValueError:
        return None


def parse_sites_csv(path):
    """{date: [{name, lat, lon}]} from a CSV or tab-separated export."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        first = f.readline()
        f.seek(0)
        rows = csv.DictReader(f, delimiter="\t" if "\t" in first else ",")

        def column(*names):
            return next((c for c in rows.fieldnames or [] if c.strip().casefold() in names), None)

        date_col = column("date", "site_date")
        name_col = column("name", "site_name", "site")
        lat_col, lon_col = column("lat", "latitude", "point_y"), column("lon", "longitude", "point_x")
        status_col = column("load_status")
        if not date_col or not name_col:
            raise ValueError("the file needs columns for the date and the site name")
        sites = {}
        for row in rows:
            day, name = parse_date(row[date_col]), (row[name_col] or "").strip()
            if not day or not name or (status_col and row[status_col] == "invalid"):
                continue
            try:
                lat, lon = float(row[lat_col]), float(row[lon_col])
                if not lat or not lon:
                    lat = lon = None
            except (KeyError, TypeError, ValueError):
                lat = lon = None
            found = sites.setdefault(day, [])
            if all(s["name"] != name for s in found):
                found.append({"name": name, "lat": lat, "lon": lon})
    return sites


def resource(name):
    """A file shipped with the app, or in build/ when run from source."""
    bundled = getattr(sys, "_MEIPASS", None)
    return Path(bundled) / name if bundled else Path(__file__).resolve().parent / "build" / name


def load_data(imported=None):
    data = json.loads(resource("data.json").read_text(encoding="utf-8"))
    if imported and Path(imported).exists():
        for day, sites in parse_sites_csv(imported).items():
            # keep a built-in position if the imported list has none
            old = {s["name"]: s for s in data["sites"].get(day, [])}
            data["sites"][day] = [s if s["lat"] is not None else old.get(s["name"], s)
                                  for s in sites]
    return data


# --- matching ----------------------------------------------------------------

def author_agrees(existing, key, full):
    """Whether the name in a photo is the person the dropdown key stands for."""
    squash = lambda s: " ".join((s or "").split()).casefold()
    return squash(existing) in {squash(full), squash(full.split(":")[0]), key.casefold()}


def guess_author(existing, authors):
    """The dropdown key for the name already in a photo, or ''."""
    if not existing:
        return ""
    for key, full in authors.items():
        if author_agrees(existing, key, full):
            return key
    words = existing.split()
    first = words[0].strip(":").upper() if words else ""
    # cameras (MMAP_A_2005) differ by a character, so a near miss is another camera
    people = [k for k in authors if not any(c.isdigit() for c in k)]
    close = difflib.get_close_matches(first, people, 1, 0.8)
    return close[0] if close else ""


def match_subject(text, subjects):
    """The list's spelling of a subject, or the text as it is."""
    wanted = plain(text)
    wanted = SUBJECT_ALIASES.get(wanted, wanted)
    known = {plain(s): s for s in subjects}
    close = difflib.get_close_matches(wanted, known, 1, 0.85)
    return known[close[0]] if close else text


def match_site(title, sites):
    return next((s["name"] for s in sites if plain(s["name"]) == plain(title)), title)


def metres(here, site):
    if not here or site.get("lat") is None:
        return math.inf
    dy = (here[0] - site["lat"]) * 111_320
    dx = (here[1] - site["lon"]) * 111_320 * math.cos(math.radians(here[0]))
    return math.hypot(dx, dy)


def suggest_site(sites, here):
    """(site name or '', why) for a photo with no title. Never guesses by time."""
    if not sites:
        return "", "no site listed for this date"
    if len(sites) == 1:
        return sites[0]["name"], "only site that day"
    distance, name = min((metres(here, s), s["name"]) for s in sites)
    if distance <= GPS_WITHIN_METRES:
        return name, f"GPS, {distance:.0f} m away"
    return "", f"{len(sites)} sites that day"


# --- photos ------------------------------------------------------------------

def exiftool_path():
    name = "exiftool.exe" if os.name == "nt" else "exiftool"
    places = [os.environ.get("EXIFTOOL")]
    if getattr(sys, "frozen", False):
        places.append(Path(sys.executable).parent / "exiftool" / name)
    places.append(shutil.which("exiftool"))
    # an app started from the Finder has a short PATH
    places += ["/opt/homebrew/bin/exiftool", "/usr/local/bin/exiftool"]
    found = next((str(p) for p in places if p and Path(p).is_file()), None)
    if not found:
        raise RuntimeError("ExifTool was not found")
    return found


def run_exiftool(args):
    """Arguments go in as UTF-8 on stdin, so that Lao and Thai survive Windows."""
    return subprocess.run(
        [exiftool_path(), "-@", "-"], input="\n".join(args) + "\n", capture_output=True,
        encoding="utf-8", errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def find_images(paths):
    """The image files among paths, looking inside folders."""
    found = []
    for path in map(Path, paths):
        if path.is_dir():
            inside = sorted(p for p in path.rglob("*") if not any(
                part.startswith(".") or part == BACKUP_FOLDER
                for part in p.relative_to(path).parts))
        else:
            inside = [path]
        found += [p.resolve() for p in inside
                  if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES
                  and not p.name.startswith(".")]
    return list(dict.fromkeys(found))


def text_of(value):
    if isinstance(value, list):
        value = "; ".join(map(str, value))
    return "" if value is None else str(value).strip()


def date_from_name(name):
    m = re.search(r"(20\d{2})(\d{2})(\d{2})", name)
    return parse_date("-".join(m.groups())) if m else None


def read_photos(paths):
    """One dict per readable photo: what is in it now."""
    if not paths:
        return []
    args = ["-j", "-n", "-G1", "-m", "-charset", "filename=utf8",
            "-Composite:GPSLatitude", "-Composite:GPSLongitude", "-File:FileType"]
    args += [f"-{t}" for tags in TAGS.values() for t in tags]
    args += [f"-{t}" for t in (*DESCRIPTIONS, KEYWORDS)]
    run = run_exiftool(args + [str(p) for p in paths])
    if not run.stdout:
        raise RuntimeError(run.stderr.strip() or "ExifTool returned nothing")
    found = {os.path.normcase(os.path.normpath(m["SourceFile"])): m
             for m in json.loads(run.stdout)}
    photos = []
    for path in paths:
        meta = found.get(os.path.normcase(os.path.normpath(str(path))))
        if not meta or "File:FileType" not in meta:
            continue
        photo = {"path": Path(path), "meta": meta}
        for field, tags in TAGS.items():
            photo[field] = next((text_of(meta[t]) for t in tags if text_of(meta.get(t))), "")
        photo["description"] = next(
            (text_of(meta[t]) for t in DESCRIPTIONS if text_of(meta.get(t))), "")
        photo["date"] = parse_date(photo["date"]) or date_from_name(Path(path).name) or ""
        photo["rating"] = stars(meta)
        lat, lon = meta.get("Composite:GPSLatitude"), meta.get("Composite:GPSLongitude")
        photo["here"] = (lat, lon) if lat and lon else None
        photos.append(photo)
    return photos


def stars(meta):
    """A photo's rating, 0 (none) to 5. A "rejected" rating of -1 counts as none."""
    for tag in TAGS["rating"][:2]:
        try:
            return min(max(int(meta[tag]), 0), 5)
        except (KeyError, TypeError, ValueError):
            pass
    return 0


def keywords(meta):
    value = meta.get(KEYWORDS, [])
    return [str(v) for v in (value if isinstance(value, list) else [value])]


def new_keywords(meta, subject):
    """The photo's keywords with the subject among them, in place of its old one."""
    old = text_of(meta.get(TAGS["subject"][0]))
    kept = [k for k in keywords(meta) if k not in (old, subject)]
    return kept + [subject]


def lines_of(text):
    """A comment as it is compared and written: line breaks kept, ends trimmed."""
    return "\n".join((text or "").splitlines()).strip()


def changes(photo, author, title, subject, day, comment="", rating=None):
    """
    The tags to write. An empty value never erases anything. A rating of 0 does
    mean "no rating"; None leaves the rating alone.
    """
    meta, write = photo["meta"], {}
    for field, value in (("author", author), ("title", title), ("subject", subject)):
        value = " ".join((value or "").splitlines()).strip()
        if value and any(text_of(meta.get(t)) != value for t in TAGS[field]):
            write.update({t: value for t in TAGS[field]})
    subject = " ".join((subject or "").splitlines()).strip()
    if subject:
        wanted = new_keywords(meta, subject)
        if sorted(wanted) != sorted(keywords(meta)):
            write[KEYWORDS] = wanted
    # only an edited comment is written, so that Save never copies one between tags
    comment = lines_of(comment)
    now = next((text_of(meta[t]) for t in TAGS["comment"] if text_of(meta.get(t))), "")
    if comment and comment != lines_of(now):
        write.update({t: comment for t in TAGS["comment"]})
    # like the comment, written only when changed
    if rating is not None and rating != stars(meta):
        xmp, exif, percent = TAGS["rating"]
        write.update({xmp: str(rating), exif: str(rating), percent: str(PERCENT[rating])})
    if day:
        tag = TAGS["date"][0]
        old = text_of(meta.get(tag))
        if parse_date(old) != day:
            time = old[11:19] if len(old) >= 19 else "00:00:00"
            write[tag] = f"{day.replace('-', ':')} {time}"
    return write


def changed_fields(write):
    """Which of the fields the tags from changes() belong to."""
    fields = {field for field, tags in TAGS.items() if any(t in write for t in tags)}
    return fields | ({"subject"} if KEYWORDS in write else set())


def argument(tag, value):
    """
    One line of ExifTool's argument file, for use with -E: the value is HTML-escaped
    so that a line break does not end the argument.
    """
    return f"-{tag}={html.escape(value, quote=False)}".replace("\n", "&#xa;")


def save(path, write):
    args = ["-overwrite_original", "-P", "-m", "-n", "-E", "-charset", "filename=utf8"]
    for tag, value in write.items():
        # a list is written one item at a time, and replaces what was there
        args += [argument(tag, v) for v in (value if isinstance(value, list) else [value])]
    run = run_exiftool(args + [str(path)])
    if run.returncode:
        raise RuntimeError(run.stderr.strip() or "ExifTool failed")

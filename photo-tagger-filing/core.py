"""Reading, matching and writing photo metadata. No user interface here."""
import csv
import difflib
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
UNCLASSIFIED = "Unclassified"
DATE_FOLDER = re.compile(r"\d{4}_\d\d_\d\d ")
# also the older spelling with hyphens
SITE_FOLDER = re.compile(r"\d{4}[-_]\d\d[-_]\d\d \S")
GPS_WITHIN_METRES = 300

# what photo-pipeline/process_photos.py uses, plus XMP Description, which Windows
# also sets from the title
TAGS = {
    "author": ("IFD0:Artist", "IFD0:XPAuthor", "XMP-dc:Creator"),
    "title": ("IFD0:XPTitle", "XMP-dc:Title", "IFD0:ImageDescription", "XMP-dc:Description"),
    "subject": ("IFD0:XPSubject",),
    "date": ("ExifIFD:DateTimeOriginal",),
}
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
    close = difflib.get_close_matches(first, authors, 1, 0.8)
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
    args += [f"-{t}" for tags in TAGS.values() for t in tags] + [f"-{KEYWORDS}"]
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
        photo["date"] = parse_date(photo["date"]) or date_from_name(Path(path).name) or ""
        lat, lon = meta.get("Composite:GPSLatitude"), meta.get("Composite:GPSLongitude")
        photo["here"] = (lat, lon) if lat and lon else None
        photos.append(photo)
    return photos


def keywords(meta):
    value = meta.get(KEYWORDS, [])
    return [str(v) for v in (value if isinstance(value, list) else [value])]


def new_keywords(meta, subject):
    """The photo's keywords with the subject among them, in place of its old one."""
    old = text_of(meta.get(TAGS["subject"][0]))
    kept = [k for k in keywords(meta) if k not in (old, subject)]
    return kept + [subject]


def changes(photo, author, title, subject, day):
    """The tags to write. An empty value never erases anything."""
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
    if day:
        tag = TAGS["date"][0]
        old = text_of(meta.get(tag))
        if parse_date(old) != day:
            time = old[11:19] if len(old) >= 19 else "00:00:00"
            write[tag] = f"{day.replace('-', ':')} {time}"
    return write


# --- filing ------------------------------------------------------------------

def safe_name(name):
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "-", name).strip(" .") or "Unnamed"


def classify(author, title, subject, day, sites, subjects):
    """(folder under the destination, what is missing or unknown)."""
    problems = []
    if not author:
        problems.append("no author")
    if not day:
        problems.append("no date")
    if not title:
        problems.append("no site")
    elif day and title not in [s["name"] for s in sites.get(day, [])]:
        problems.append("site not listed for that date")
    if not subject:
        problems.append("no subject")
    elif subject not in subjects:
        problems.append("unknown subject")
    if problems:
        return Path(UNCLASSIFIED), problems
    return Path(f"{day.replace('-', '_')} {safe_name(title)}", safe_name(subject)), []


def filed_root(path):
    """The destination folder that path was filed under, or None if it was not."""
    path = Path(path)
    for folder in path.parents:
        if folder.name == UNCLASSIFIED:
            return folder.parent
    if len(path.parents) > 2 and DATE_FOLDER.match(path.parent.parent.name):
        return path.parents[2]
    return None


def in_site_folder(path):
    """Whether the photo sits somewhere inside a "date Site" folder."""
    folders = Path(path).parts[:-1]
    return UNCLASSIFIED not in folders and any(SITE_FOLDER.match(f) for f in folders)


def stays_in(source, root):
    """
    The folder under root that an incompletely classified photo must stay in
    because it is already filed there, or None.
    """
    try:
        inside = Path(source).resolve().relative_to(Path(root).resolve())
    except ValueError:
        return None
    return inside.parent if in_site_folder(inside) else None


def output_root(folder):
    """The destination meant when a folder inside one is chosen."""
    folder = Path(folder).resolve()
    while True:
        if folder.name == UNCLASSIFIED or DATE_FOLDER.match(folder.name):
            folder = folder.parent
        elif DATE_FOLDER.match(folder.parent.name):
            folder = folder.parent.parent
        else:
            return folder


def already_there(paths, root):
    """
    {path: [folders]} for each photo in paths whose name another file under root
    already has, whatever its folder. The photo's own file does not count.
    """
    root = Path(root).resolve()
    by_name = {}
    for found in find_images([root]):
        by_name.setdefault(found.name.casefold(), []).append(found)
    clashes = {}
    for path in map(Path, paths):
        others = [p for p in by_name.get(path.name.casefold(), []) if not os.path.samefile(p, path)]
        if others:
            clashes[path] = [p.parent.relative_to(root).as_posix() for p in others]
    return clashes


def place(source, root, folder, write):
    """
    Put the photo, with the tags in write, into root/folder. Returns (path, what
    was done). A photo this app had filed under root is moved; any other is left
    where it is and copied. Nothing already there is overwritten.
    """
    source, root = Path(source), Path(root).resolve()
    target_folder = root / folder
    target_folder.mkdir(parents=True, exist_ok=True)
    in_place = os.path.samefile(source.parent, target_folder)
    if in_place and not write:
        return source, "unchanged"
    partial = target_folder / f".partial-{source.name}"
    try:
        shutil.copy2(source, partial)
        if write:
            tag_file(partial, write)
        if in_place:
            os.replace(partial, source)
            return source, "updated"
        target, number = target_folder / source.name, 1
        while target.exists() and target.read_bytes() != partial.read_bytes():
            number += 1
            target = target_folder / f"{source.stem}_{number}{source.suffix}"
        if not target.exists():
            os.rename(partial, target)
    finally:
        partial.unlink(missing_ok=True)
    was_filed = filed_root(source)
    if was_filed is None or not os.path.samefile(was_filed, root):
        return target, "copied"
    source.unlink()
    for empty in (source.parent, source.parent.parent):
        if empty != root:
            try:
                if [p.name for p in empty.iterdir()] == [".DS_Store"]:
                    (empty / ".DS_Store").unlink()
                empty.rmdir()           # only succeeds if nothing is left
            except OSError:
                break
    return target, "moved"


def tag_file(path, write):
    args = ["-overwrite_original", "-P", "-m", "-n", "-charset", "filename=utf8"]
    for tag, value in write.items():
        # a list is written one item at a time, and replaces what was there
        args += [f"-{tag}={v}" for v in (value if isinstance(value, list) else [value])]
    run = run_exiftool(args + [str(path)])
    if run.returncode:
        raise RuntimeError(run.stderr.strip() or "ExifTool failed")

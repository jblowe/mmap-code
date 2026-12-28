#!/usr/bin/env python3
"""
nightly_photos.py - copy classified photos from the users' Box folders into
sites/, bring originals/ up to date from sites/, and report on both.

    python3 nightly_photos.py PHOTO_DIR [--box REMOTE] [--out DIR] [--dry-run]

PHOTO_DIR holds originals/ (a copy of REMOTE/sites) and user_photos/ (a copy of
REMOTE/users). CONNECT_STRING names the database. Needs rclone and ExifTool.

A photo is copied to sites/"date Site"/Subject when it has an author, a title
that is a Site_Name in tblSite, a subject from IMAGE_TYPES, and the date of
that site's visit. Studio shots are taken later, so their date is not checked.
Names must match exactly, including case. The first run leaves everything
already in sites/ where it is. Other copies of the same picture in sites/ are moved to
SitePhotos-replaced/, not deleted. A photo already copied is left alone until
its owner changes its metadata, so a correction made in sites/ stays.

The report is written to DIR as photos.md and photos.txt. --dry-run changes
nothing in Box or originals/; it does refresh user_photos/.

Easiest to run as: ./nightly_photos.sh
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from csv_to_postgres import _import_psycopg
from generate_site_catalog import IMAGE_TYPES
from load_tablet_sites import day_of
from validate_database import LONG_LIST, SITE_FOLDER, Section, closest, markdown, nfc, plain_text, summary_rows

# Misc and Artifacts are older spellings, not to be used for new photos
SUBJECTS = [label for label, _ in IMAGE_TYPES if label not in ("Misc", "Artifacts")]
AUTHORS_FILE = Path(__file__).resolve().parents[2] / "photo-pipeline" / "mmap-names.toml"
PICTURES = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".heic"}
NOT_SHOWN = {".heic"}           # build_derivatives.sh makes nothing from these
SKIPPED_FOLDERS = {"originals_backup"}
# taken in the lab, on some later day
STUDIO = {"Studio bag shot", "Studio artifact shot"}
FIELDS = ("author", "title", "subject", "date")
TAGS = {
    "author": ("IFD0:XPAuthor", "IFD0:Artist", "XMP-dc:Creator"),
    "title": ("IFD0:XPTitle", "XMP-dc:Title"),
    "subject": ("IFD0:XPSubject",),
    "date": ("ExifIFD:DateTimeOriginal", "XMP-exif:DateTimeOriginal"),
}
EXTRA_TAGS = ("IFD0:ImageDescription",)


# ---------------------------------------------------------------- reading photos

def text_of(value):
    if isinstance(value, list):
        value = value[0] if value else ""
    return " ".join(str(value if value is not None else "").split())


def metadata(tags, site_names=()):
    """{author, title, subject, date} from ExifTool's output; '' where missing."""
    meta = {field: next((text_of(tags[t]) for t in names if text_of(tags.get(t))), "")
            for field, names in TAGS.items()}
    # cameras put their own text in the description, so it counts only if it names a site
    described = text_of(tags.get("IFD0:ImageDescription"))
    if not meta["title"] and described in site_names:
        meta["title"] = described
    match = re.match(r"(\d{4})[:/-](\d\d)[:/-](\d\d)", meta["date"])
    meta["date"] = "-".join(match.groups()) if match and match.group(1) != "0000" else ""
    meta["title"] = nfc(meta["title"])
    return meta


def list_files(root):
    """{relative path: stat} of the files, without hidden ones and backup copies."""
    found = {}
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIPPED_FOLDERS)
        for name in sorted(names):
            if not name.startswith("."):
                path = Path(folder) / name
                found[path.relative_to(root).as_posix()] = path.stat()
    return found


def exiftool(paths):
    """ExifTool's tags for each path, in batches. A file it cannot read is left out."""
    wanted = [t for names in TAGS.values() for t in names] + list(EXTRA_TAGS)
    for start in range(0, len(paths), 500):
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".args") as args:
            args.write("\n".join(map(str, paths[start:start + 500])) + "\n")
            args.flush()
            run = subprocess.run(
                ["exiftool", "-j", "-G1", "-n", "-charset", "filename=utf8",
                 "-api", "ImageHashType=SHA256", "-File:ImageDataHash",
                 *[f"-{t}" for t in wanted], "-@", args.name],
                capture_output=True, text=True, encoding="utf-8", errors="replace")
        if run.stdout.strip():
            yield from json.loads(run.stdout)
        elif run.returncode:
            raise RuntimeError(f"ExifTool failed: {run.stderr.strip()[:500]}")


def read_photos(root, cache, site_names=()):
    """
    {relative path: {meta, picture}} for every file; non-pictures have neither.
    cache saves reading a file again: a rewrite changes its change time, even
    when its size and modified date stay the same.
    """
    records, unread = {}, {}
    for relative, stat in list_files(root).items():
        key = [stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns]
        if Path(relative).suffix.lower() not in PICTURES:
            records[relative] = {"other": True}
        elif cache.get(relative, {}).get("key") == key:
            records[relative] = cache[relative]
        else:
            records[relative] = {"key": key, "tags": None}
            unread[str(Path(root) / relative)] = relative
    for tags in exiftool(list(unread)):
        record = records[unread[tags.pop("SourceFile")]]
        record["picture"] = tags.pop("File:ImageDataHash", "")
        record["tags"] = tags
    for relative, record in records.items():
        if "other" not in record:
            record["meta"] = metadata(record["tags"] or {}, site_names)
    cache.clear()
    cache.update({p: {k: r[k] for k in ("key", "tags", "picture") if k in r}
                  for p, r in records.items() if "other" not in r and r["tags"] is not None})
    return records


# ---------------------------------------------------------------- the rules

def author_known(name, authors):
    squash = lambda s: " ".join(s.split())
    return any(squash(name) in {squash(full), squash(full.split(":")[0]), squash(key)}
               for key, full in authors.items())


def subject_label(text):
    """The subject if it is in the list, spelled exactly so; else ''."""
    return text if text in SUBJECTS else ""


def problems(record, sites):
    """Why the photo cannot be copied; empty when it can."""
    if record.get("tags") is None or not record.get("picture"):
        return ["could not be read"]
    meta, out = record["meta"], []
    if not meta["author"]:
        out.append("no author")
    title = meta["title"]
    if not title:
        out.append("no title")
    elif title not in sites:
        out.append("title names no site")
    elif re.search(r'[\\/:*?"<>|]', title):
        out.append("site name cannot be a folder name")
    if not meta["subject"]:
        out.append("no subject")
    elif not subject_label(meta["subject"]):
        out.append("subject not in the list")
    studio = meta["subject"] in STUDIO
    if not meta["date"] and not studio:
        out.append("no date")
    if title in sites:
        if not sites[title]:
            out.append("site has no Site_Date")
        elif meta["date"] and meta["date"] != sites[title] and not studio:
            out.append("date differs from Site_Date")
    return out


def folder_of(path):
    return path.rsplit("/", 1)[0] if "/" in path else ""


def site_folders(originals):
    """{site name: its 'date site' folders in originals/}"""
    folders = defaultdict(set)
    for path in originals:
        match = SITE_FOLDER.match(path.split("/")[0])
        if match and "/" in path:
            folders[nfc(match.group(4).strip())].add(path.split("/")[0])
    return folders


def destination(meta, sites, folders, originals):
    """
    sites/ folder for a complete photo, using the folders already there. Box
    ignores case, so a folder differing only in case is the same folder.
    """
    day = sites[meta["title"]].replace("-", "_")
    existing = sorted(folders.get(meta["title"], []))
    site = next((f for f in existing if f[:10].replace("-", "_") == day),
                existing[0] if existing else f"{day} {meta['title']}")
    label = subject_label(meta["subject"])
    under = {p.split("/")[1] for p in originals if p.startswith(site + "/") and p.count("/") > 1}
    return f"{site}/{next((u for u in sorted(under) if u.casefold() == label.casefold()), label)}"


def free_name(folder, name, taken):
    stem, suffix, n = Path(name).stem, Path(name).suffix, 1
    path = f"{folder}/{name}"
    while path.casefold() in taken:
        n += 1
        path = f"{folder}/{stem}_{n}{suffix}"
    return path


def baseline(users, originals, sites):
    """
    For the first run: every picture already in sites/ counts as copied, so it
    stays where it is until its owner changes its metadata.
    """
    where = {}
    for path, record in sorted(originals.items()):
        if record.get("picture"):
            where.setdefault(record["picture"], path)
    state = {}
    # a complete photo speaks for its picture before an incomplete one does
    ordered = sorted(users.items(), key=lambda item: ("other" in item[1] or bool(problems(item[1], sites)), item[0]))
    for path, record in ordered:
        picture = record.get("picture")
        if picture in where:
            state.setdefault(picture, {"meta": record["meta"], "dest": where[picture],
                                       "source": path, "baseline": True})
    return state


def plan(users, originals, sites, state):
    """
    What to do tonight. users and originals are {path: record}; sites is
    {name: 'YYYY-MM-DD' or ''}; state is {picture: {meta, dest, source}} of what
    was copied before. Returns (actions, {user path: status}, conflicts, hand changes).
    """
    status, complete = {}, defaultdict(list)
    for path, record in sorted(users.items()):
        if "other" in record:
            status[path] = ["not a photo"]
        elif why := problems(record, sites):
            status[path] = why
        else:
            complete[record["picture"]].append(path)

    copies = defaultdict(list)          # picture -> where it is in originals/
    for path, record in sorted(originals.items()):
        if record.get("picture"):
            copies[record["picture"]].append(path)
    folders = site_folders(originals)
    taken = {p.casefold() for p in originals}

    actions, conflicts, changed = [], [], []
    for picture, paths in sorted(complete.items(), key=lambda item: item[1][0]):
        metas = {tuple(users[p]["meta"][f] if f != "subject" else subject_label(users[p]["meta"][f])
                       for f in FIELDS) for p in paths}
        if len(metas) > 1:
            conflicts.append([(p, users[p]["meta"]) for p in paths])
            status.update({p: ["same picture, different metadata"] for p in paths})
            continue
        source, meta = paths[0], users[paths[0]]["meta"]
        done = state.get(picture)
        if done and done["meta"] == meta:
            if done.get("baseline"):            # as it was; nothing to compare with
                status.update({p: ["already in sites"] for p in paths})
                continue
            status.update({p: ["copied earlier"] for p in paths})
            now = originals.get(done["dest"])
            if not now or now.get("picture") != picture:
                where = copies.get(picture)
                changed.append([source, done["dest"],
                                f"now at {', '.join(where)}" if where else "no longer in sites/"])
            elif differ := [f for f in FIELDS if now["meta"][f] != meta[f]]:
                changed.append([source, done["dest"], "; ".join(
                    f"{f} now '{now['meta'][f]}'" for f in differ)])
            continue
        folder = destination(meta, sites, folders, originals)
        keep = next((p for p in copies.get(picture, [])
                     if folder_of(p) == folder and originals[p]["meta"] == meta), "")
        aside = [p for p in copies.get(picture, []) if p != keep]
        dest = keep or free_name(folder, Path(source).name, taken - {p.casefold() for p in aside})
        taken.add(dest.casefold())
        folders[meta["title"]].add(folder.split("/")[0])
        actions.append({"picture": picture, "source": source, "meta": meta, "dest": dest,
                        "upload": not keep, "aside": aside})
        status.update({p: ["already in sites" if keep else "to copy"] for p in paths})
    return actions, status, conflicts, changed


# ---------------------------------------------------------------- Box

def rclone(*args):
    run = subprocess.run(["rclone", *map(str, args)], capture_output=True, text=True, errors="replace")
    if run.returncode:
        raise RuntimeError(f"rclone {args[0]} failed: {run.stderr.strip()[-600:]}")
    return run.stderr


def mirror(source, dest, replaced, max_delete, dry_run):
    """Make dest match source. What it replaces or removes goes to replaced."""
    return rclone("sync", source, dest, "--checksum", "--track-renames", "--backup-dir", replaced,
                  "--max-delete", max_delete, "--exclude", ".*", "--exclude", ".*/**", "-v",
                  *(["--dry-run"] if dry_run else []))


def carry_out(action, box, user_dir, replaced):
    """Upload, then move the older copies aside; aside first when it holds the name."""
    def aside(path):
        rclone("moveto", f"{box}/sites/{path}", f"{replaced}/{path}")

    blocking = [p for p in action["aside"] if p.casefold() == action["dest"].casefold()]
    for path in blocking:
        aside(path)
    if action["upload"]:
        rclone("copyto", user_dir / action["source"], f"{box}/sites/{action['dest']}")
    for path in action["aside"]:
        if path not in blocking:
            aside(path)


# ---------------------------------------------------------------- the report

def limited(section, title, headers, rows):
    section.table(title, headers, rows[:LONG_LIST])
    if len(rows) > LONG_LIST:
        section.note(f"{len(rows) - LONG_LIST:,} more not listed.")


def has_metadata(record):
    return any(record["meta"][f] for f in ("author", "title", "subject"))


def user_of(path):
    """Whose folder a path under users/ is in: users/<any group, e.g. a year>/<user>/..."""
    parts = path.split("/")
    return parts[1] if len(parts) > 2 else "(not in a user's folder)"


def report_users(users, status):
    s = Section(1, "User folders")
    by_user = defaultdict(list)
    for path in users:
        by_user[user_of(path)].append(path)
    rows = []
    for user, paths in sorted(by_user.items()):
        photos = [users[p] for p in paths if "other" not in users[p]]
        rows.append([user, len(paths), len(photos),
                     *[sum(bool(r["meta"][f]) for r in photos) for f in FIELDS],
                     sum(map(has_metadata, photos)), sum(not has_metadata(r) for r in photos),
                     sum(status[p][0] in ("to copy", "already in sites", "copied earlier") for p in paths)])
    s.table("Files and metadata, by user",
            ["User", "Files", "Photos", "Author", "Title", "Subject", "Date",
             "Tagged", "Not tagged", "Complete"], rows)
    waiting = Counter(why for path, whys in status.items() for why in whys
                      if whys[0] not in ("to copy", "already in sites", "copied earlier"))
    s.table("Why photos are not copied (a photo can have several reasons)", ["Reason", "Files"],
            [[why, n] for why, n in waiting.most_common()])
    photos = [r for r in users.values() if "other" not in r]
    s.count("Photos in user folders", len(photos))
    s.count("Photos with no author, title or subject", sum(not has_metadata(r) for r in photos))
    return s


def report_originals(originals):
    s = Section(2, "originals/")
    photos = {p: r for p, r in originals.items() if "other" not in r}
    filled = Counter(sum(bool(r["meta"][f]) for f in ("author", "title", "subject"))
                     for r in photos.values())
    tops = {p.split("/")[0] for p in originals if "/" in p}
    s.table("Files and metadata", ["What", "Count"], [
        ["Files", len(originals)], ["Photos", len(photos)],
        ["With author, title and subject", filled[3]], ["With some of them", filled[1] + filled[2]],
        ["With none", filled[0]], ["Site folders", len(tops)]])
    kinds = defaultdict(lambda: [set(), 0])
    for path in originals:
        parts = path.split("/")
        kind = parts[1] if len(parts) > 2 else "(no type folder)"
        kinds[kind][0].add(parts[0])
        kinds[kind][1] += 1
    s.table("Subfolders of site folders, by type", ["Type", "Site folders", "Files"],
            [[kind, len(found), n] for kind, (found, n) in sorted(kinds.items())])
    s.count("Files in originals/", len(originals))
    s.count("Photos in originals/ with no author, title or subject", filled[0])
    return s


def report_actions(actions, failed, dry_run):
    s = Section(3, "Planned for the next run" if dry_run else "What this run did")
    unsuccessful = {source for source, _ in failed}
    actions = [a for a in actions if a["source"] not in unsuccessful]
    copied = [a for a in actions if a["upload"]]
    aside = [[p, a["dest"]] for a in actions for p in a["aside"]]
    will = "To be copied" if dry_run else "Copied"
    limited(s, f"{will} into sites/", ["User photo", "To"], [[a["source"], a["dest"]] for a in copied])
    limited(s, "To be set aside" if dry_run else "Set aside",
            ["Old copy in sites/", "Replaced by"], aside)
    if failed:
        s.table("Failed", ["User photo", "Error"], failed)
    s.count(f"{will}", len(copied))
    s.count("Older copies to set aside" if dry_run else "Older copies set aside", len(aside))
    s.count("Failed", len(failed))
    return s


def report_discrepancies(users, originals, status, conflicts, changed, sites, authors):
    s = Section(4, "Discrepancies")
    tops = Counter(p.split("/")[0] for p in originals)
    no_site = []
    for folder, n in sorted(tops.items()):
        match = SITE_FOLDER.match(folder)
        name = nfc(match.group(4).strip() if match else folder)
        if name not in sites:
            no_site.append([folder, n, closest(name, sorted(sites))])
    s.table("Folders in originals/ that match no site (not in the Site Catalog)",
            ["Folder", "Files", "Perhaps"], no_site)

    everything = [("users/" + p, r) for p, r in sorted(users.items()) if "other" not in r]
    everything += [("originals/" + p, r) for p, r in sorted(originals.items()) if "other" not in r]
    for field, title, wrong, suggest in (
            ("author", "Author names not in the list", lambda v: not author_known(v, authors), None),
            ("title", "Titles that name no site", lambda v: v not in sites,
             lambda v: closest(v, sorted(sites))),
            ("subject", "Subjects not in the list", lambda v: not subject_label(v), None)):
        found = defaultdict(list)
        for path, record in everything:
            value = record["meta"][field]
            if value and wrong(value):
                found[value].append(path)
        limited(s, title, ["Value", "Photos", "Perhaps" if suggest else "First"],
                [[v, len(p), suggest(v) if suggest else p[0]] for v, p in sorted(found.items())])
        s.count(title, len(found))

    dates = [["users/" + p, r["meta"]["title"], r["meta"]["date"], sites[r["meta"]["title"]]]
             for p, r in sorted(users.items())
             if "date differs from Site_Date" in status.get(p, [])]
    limited(s, "Photo date differs from the site visit (not copied)",
            ["Photo", "Site", "Photo date", "Site_Date"], dates)

    disagree = []
    for path, record in sorted(originals.items()):
        if "other" in record:
            continue
        parts, meta = path.split("/"), record["meta"]
        match = SITE_FOLDER.match(parts[0])
        if meta["title"] and match and meta["title"] != nfc(match.group(4).strip()):
            disagree.append([path, "title", meta["title"]])
        if meta["subject"] and len(parts) > 2 and meta["subject"] != parts[1]:
            disagree.append([path, "subject", meta["subject"]])
    limited(s, "Metadata in originals/ that disagrees with the folder", ["Photo", "Field", "Metadata"],
            disagree)
    limited(s, "Same picture, different metadata, in user folders (none copied)",
            ["Photo", "Author", "Title", "Subject", "Date"],
            [["users/" + p, *[m[f] for f in FIELDS]] for group in conflicts for p, m in group])
    limited(s, "Changed directly in sites/ since it was copied (left alone)",
            ["User photo", "Copied to", "Now"], changed)

    places = defaultdict(list)
    for path, record in sorted(originals.items()):
        if record.get("picture"):
            places[record["picture"]].append(path)
    repeated = [[p[0], len(p), ", ".join(p[1:])] for p in places.values() if len(p) > 1]
    limited(s, "Same picture more than once in originals/", ["Photo", "Copies", "Also at"], repeated)
    hidden = ["users/" + p for p in users if Path(p).suffix.lower() in NOT_SHOWN]
    hidden += ["originals/" + p for p in originals if Path(p).suffix.lower() in NOT_SHOWN]
    limited(s, "Photos the Site Catalog cannot show (HEIC)", ["Photo"], [[p] for p in sorted(hidden)])

    s.count("Folders matching no site", len(no_site))
    s.count("Photos dated differently from the visit", len(dates))
    s.count("Metadata disagreeing with the folder", len(disagree))
    s.count("Pictures with conflicting metadata", len(conflicts))
    s.count("Changed directly in sites/", len(changed))
    s.count("Pictures in originals/ more than once", len(repeated))
    return s


# ---------------------------------------------------------------- the run

def read_sites(conn_string):
    """{Site_Name: 'YYYY-MM-DD' or ''}, leaving out tablet records not accepted."""
    _, _, connect = _import_psycopg()
    conn = connect(conn_string)
    cur = conn.cursor()
    cur.execute("SET TRANSACTION READ ONLY")
    cur.execute('SELECT "Site_Name", "Site_Date" FROM sites_for_report')
    sites = {nfc(" ".join(name.split())): str(day_of(date) or "")
             for name, date in cur.fetchall() if name and name.strip()}
    conn.close()
    return sites


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_json(path, data):
    partial = path.with_name(path.name + ".partial")
    partial.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(partial, path)


def run(photo_dir, box, out, sites, authors, dry_run=False, max_changes=1000, log=print):
    """One night's work. Returns the number of copies that failed."""
    stamp = f"{datetime.now():%Y-%m-%d_%H%M%S}"
    user_dir, originals_dir = photo_dir / "user_photos", photo_dir / "originals"
    state_file = photo_dir / "nightly-photos-state.json"
    cache_file = photo_dir / "nightly-photos-cache.json"
    # beside SitePhotos, so nothing set aside is mistaken for a current photo
    box_replaced = f"{box.rstrip('/')}-replaced/{stamp}"
    user_dir.mkdir(parents=True, exist_ok=True)

    def update_originals():
        return mirror(f"{box}/sites", originals_dir, photo_dir / "originals-replaced" / stamp,
                      max_changes, dry_run)

    log("Fetching the user folders")
    mirror(f"{box}/users", user_dir, photo_dir / "user_photos-replaced" / stamp, max_changes, False)
    log("Bringing originals/ up to date with sites/")
    pending = update_originals()

    log("Reading photo metadata")
    state, cache = load_json(state_file), load_json(cache_file)
    users = read_photos(user_dir, cache.setdefault("users", {}), sites)
    originals = read_photos(originals_dir, cache.setdefault("originals", {}), sites)
    save_json(cache_file, cache)
    first = not state_file.exists()
    if first:
        state = baseline(users, originals, sites)
        log(f"First run: {len(state)} pictures already in sites/ are left where they are")
    actions, status, conflicts, changed = plan(users, originals, sites, state)

    n_aside = sum(len(a["aside"]) for a in actions)
    failed, stopped = [], n_aside > max_changes
    if stopped:
        log(f"STOPPED: {n_aside} older copies would be set aside, over the limit of {max_changes}. "
            "Check the report, then raise --max-changes.")
    if not dry_run and not stopped:
        save_json(state_file, state)
        log(f"Copying {sum(a['upload'] for a in actions)} photos, setting {n_aside} aside")
        for action in actions:
            try:
                carry_out(action, box, user_dir, box_replaced)
            except RuntimeError as e:
                failed.append([action["source"], str(e)])
                continue
            state[action["picture"]] = {k: action[k] for k in ("meta", "dest", "source")}
            save_json(state_file, state)
        if actions:
            log("Bringing originals/ up to date with sites/")
            update_originals()
            originals = read_photos(originals_dir, cache["originals"], sites)
            save_json(cache_file, cache)

    header = ["MMAP photo report",
              f"Run: {datetime.now():%Y-%m-%d %H:%M}" + (" (dry run: nothing changed)" if dry_run else ""),
              f"Box: {box}",
              f"Photo folders: {photo_dir}",
              f"Sites: {len(sites)}"]
    if first:
        header.append(f"First run: {len(state)} pictures already in sites/ are left where they are.")
    if stopped:
        header.append(f"STOPPED: {n_aside} older copies would be set aside, over the limit of {max_changes}.")
    if dry_run and re.search(r"Skipped (copy|move|delete)", pending):
        header.append("originals/ does not yet match sites/ in Box; this report describes originals/ as it is.")
    sections = [report_users(users, status), report_originals(originals),
                report_actions(actions, failed, dry_run or stopped),
                report_discrepancies(users, originals, status, conflicts, changed, sites, authors)]
    out.mkdir(parents=True, exist_ok=True)
    for name, render in (("photos.md", markdown), ("photos.txt", plain_text)):
        (out / name).write_text(render(header, sections), encoding="utf-8", errors="replace")
    for row in summary_rows(sections):
        log(f"{row[0]}  {row[2]:>7}  {row[1]}")
    log(f"written: {out / 'photos.md'} and {out / 'photos.txt'}")
    return len(failed) + stopped


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("photo_dir", type=Path)
    parser.add_argument("--box", default="box:MMAP-Laos/SitePhotos", help="rclone path of SitePhotos")
    parser.add_argument("--out", type=Path, default=Path("reports"))
    parser.add_argument("--dry-run", action="store_true", help="report only")
    parser.add_argument("--max-changes", type=int, default=1000,
                        help="stop rather than remove or set aside more than this")
    args = parser.parse_args()
    conn_string = os.environ.get("CONNECT_STRING")
    if not conn_string:
        sys.exit("ERROR: set CONNECT_STRING")
    sites = read_sites(conn_string)
    if not sites:
        sys.exit("ERROR: no sites in the database")
    authors = tomllib.loads(AUTHORS_FILE.read_text(encoding="utf-8"))
    try:
        sys.exit(1 if run(args.photo_dir, args.box, args.out, sites, authors,
                          args.dry_run, args.max_changes) else 0)
    except RuntimeError as e:
        sys.exit(f"ERROR: {e}")


if __name__ == "__main__":
    main()

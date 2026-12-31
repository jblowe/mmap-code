#!/usr/bin/env python3
"""apply_metadata.py - add Author, Title and Subject to photos already in sites/.

    python3 apply_metadata.py REVIEW.csv                        # report only
    python3 apply_metadata.py REVIEW.csv --folder "2009_..." --write
    python3 apply_metadata.py REVIEW.csv --all --write

REVIEW.csv is ../legacy-photo-analysis/review-metadata.csv. Without --write
nothing is changed, in Box or anywhere else. Runs on EC2, where originals/ is
the copy of Box sites/ that the last nightly run made. See README.md.
"""
import argparse
import csv
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
# the tags written for each field, and others that may already hold it
TAGS = {
    "author": ("IFD0:XPAuthor", "IFD0:Artist", "XMP-dc:Creator"),
    "title": ("IFD0:XPTitle", "XMP-dc:Title"),
    "subject": ("IFD0:XPSubject",),
}
ALSO_READ = {"author": ("IPTC:By-line",), "title": (), "subject": ()}
CHUNK = 20          # files uploaded after one look at what is in Box
NIGHTLY_LOCK = "/tmp/nightly_photos.lock"
REPORT = ["original_path", "status", "author", "title", "subject",
          "new_author", "new_title", "new_subject"]


def squash(text):
    return " ".join(str(text or "").split())


def run(command, **options):
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", **options)
    if done.returncode:
        raise RuntimeError(f"{command[0]} failed: {done.stderr.strip()[-600:]}")
    return done.stdout


def top(path):
    """The site folder of a path below sites/."""
    return path.split("/")[0] if "/" in path else ""


def hidden(path):
    return any(part.startswith(".") for part in path.split("/"))


# ---------------------------------------------------------------- what is where

def box_listing(box, folder=None):
    """{path below sites/: SHA1} of the files in Box, or in one site folder."""
    where = f"{box}/sites/{folder}" if folder else f"{box}/sites"
    found = json.loads(run(["rclone", "lsjson", where, "-R", "--files-only",
                            "--hash", "--hash-type", "sha1"]))
    prefix = f"{folder}/" if folder else ""
    return {prefix + f["Path"]: f.get("Hashes", {}).get("sha1", "")
            for f in found if not hidden(f["Path"])}


def sha1(path):
    digest = hashlib.sha1()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def local_listing(root):
    found = {}
    for path in root.rglob("*"):
        name = path.relative_to(root).as_posix()
        if path.is_file() and not hidden(name):
            found[name] = sha1(path)
    return found


def changed_folders(box, local):
    """{site folder: number of files that differ} between Box and originals/."""
    return Counter(top(p) for p in box.keys() | local.keys() if box.get(p) != local.get(p))


# ---------------------------------------------------------------- tags

def read_tags(root, paths, image_hash=False):
    """{path: ExifTool's tags} for files below root."""
    wanted = [t for field in TAGS for t in TAGS[field] + ALSO_READ[field]]
    args = ["-j", "-G1", "-charset", "filename=utf8", *[f"-{t}" for t in wanted]]
    if image_hash:
        args += ["-api", "ImageHashType=SHA256", "-File:ImageDataHash"]
    found = {}
    for start in range(0, len(paths), 500):
        batch = paths[start:start + 500]
        done = subprocess.run(["exiftool", "-@", "-"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace",
                              input="\n".join(args + [str(root / p) for p in batch]))
        for tags in json.loads(done.stdout or "[]"):
            found[Path(tags["SourceFile"]).relative_to(root).as_posix()] = tags
    return found


def current(tags, field):
    """The field's value in the photo now; '' if blank."""
    values = []
    for tag in TAGS[field] + ALSO_READ[field]:
        value = tags.get(tag, "")
        values.append(squash("; ".join(map(str, value)) if isinstance(value, list) else value))
    values = list(dict.fromkeys(v for v in values if v))
    return "; ".join(values) if field == "author" else (values[0] if values else "")


def decide(row, tags):
    """{field: 'fill' | 'replace' | 'kept' | 'already' | ''} for one photo."""
    actions = {}
    for field in TAGS:
        want, seen, was = squash(row[field]), current(tags, field), squash(row[f"{field}_now"])
        if not want:
            actions[field] = ""
        elif not seen:
            actions[field] = "fill"
        elif seen == want:
            actions[field] = "already"
        elif seen == was:
            actions[field] = "replace"      # the review typed over this value
        else:
            actions[field] = "kept"         # someone filled it since the review
    return actions


def to_write(actions):
    return [f for f, action in actions.items() if action in ("fill", "replace")]


def write_tags(path, row, fields):
    args = ["-overwrite_original", "-P", "-m", "-charset", "filename=utf8"]
    args += [f"-{tag}={row[field]}" for field in fields for tag in TAGS[field]]
    run(["exiftool", "-@", "-"], input="\n".join(args + [str(path)]))


# ---------------------------------------------------------------- the review file

def read_review(path, names_file):
    """The rows of the review file, authors written as mmap-names has them."""
    with open(path, newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    needed = {"original_path", *TAGS, *(f"{f}_now" for f in TAGS)}
    if not rows or needed - rows[0].keys():
        sys.exit(f"ERROR: {path} needs the columns {', '.join(sorted(needed))}")
    listed = {squash(v): v for v in tomllib.loads(names_file.read_text(encoding="utf-8")).values()}
    unknown = sorted({r["author"] for r in rows if squash(r["author"]) and squash(r["author"]) not in listed})
    if unknown:
        sys.exit(f"ERROR: authors not in {names_file.name}: {'; '.join(unknown)}")
    seen = set()
    for row in rows:
        name = row["original_path"]
        if name.startswith("/") or ".." in name.split("/") or name in seen:
            sys.exit(f"ERROR: bad or repeated path in {path}: {name}")
        seen.add(name)
        row["author"] = listed.get(squash(row["author"]), "")
        row["title"], row["subject"] = squash(row["title"]), squash(row["subject"])
    return rows


def result(row, status, actions=None):
    actions = actions or {}
    return {"original_path": row["original_path"], "status": status,
            **{f: actions.get(f, "") for f in TAGS},
            **{f"new_{f}": row[f] if actions.get(f) in ("fill", "replace") else "" for f in TAGS}}


# ---------------------------------------------------------------- writing

def nightly_running():
    try:
        import fcntl
        with open(NIGHTLY_LOCK, "a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(handle, fcntl.LOCK_UN)
    except BlockingIOError:
        return True
    except (ImportError, PermissionError):
        pass
    return False


def before_upload(folder):
    """Nothing to do; the tests use it to change Box in the middle of a run."""


def write_folder(folder, rows, box, expected, work, replaced, results):
    """Tag one site folder's photos and upload them. expected is its Box listing."""
    stage = work / "stage"
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True)
    wanted = work / "files"
    wanted.write_text("".join(r["original_path"] + "\n" for r in rows), encoding="utf-8")
    run(["rclone", "copy", f"{box}/sites", str(stage), "--files-from-raw", str(wanted), "--no-traverse"])

    fetched = [r for r in rows if (stage / r["original_path"]).is_file()
               and sha1(stage / r["original_path"]) == expected[r["original_path"]]]
    for row in rows:
        if row not in fetched:
            results.append(result(row, "skipped: changed in Box during the run"))
    before = read_tags(stage, [r["original_path"] for r in fetched], image_hash=True)

    ready = []
    for row in fetched:
        name = row["original_path"]
        actions = decide(row, before.get(name, {}))
        fields = to_write(actions)
        if not fields:
            results.append(result(row, "nothing to do", actions))
            continue
        try:
            image = before.get(name, {}).get("File:ImageDataHash")
            if not image:
                raise RuntimeError("no image data hash, so the write cannot be checked")
            write_tags(stage / name, row, fields)
            after = read_tags(stage, [name], image_hash=True)[name]
            if after.get("File:ImageDataHash") != image:
                raise RuntimeError("the image data changed")
            wrong = [f for f in fields if squash(after.get(TAGS[f][0])) != squash(row[f])]
            if wrong:
                raise RuntimeError(f"{', '.join(wrong)} did not read back")
        except RuntimeError as error:
            results.append(result(row, f"failed: {error}", actions))
            continue
        ready.append((row, actions))

    for start in range(0, len(ready), CHUNK):
        chunk = ready[start:start + CHUNK]
        before_upload(folder)
        # anything added, changed, moved or removed means someone is at work here
        now = box_listing(box, folder)
        stop = ("the nightly run is going" if nightly_running() else
                "the folder changed during the run" if now != expected else "")
        if stop:
            results += [result(r, f"skipped: {stop}", a) for r, a in ready[start:]]
            return
        wanted.write_text("".join(r["original_path"] + "\n" for r, _ in chunk), encoding="utf-8")
        run(["rclone", "copy", str(stage), f"{box}/sites", "--files-from-raw", str(wanted),
             "--checksum", "--no-traverse", "--backup-dir", replaced])
        for row, actions in chunk:
            expected[row["original_path"]] = sha1(stage / row["original_path"])
            results.append(result(row, "written", actions))


# ---------------------------------------------------------------- the run

def apply(review, originals, box, names_file, report, folders=(), skip=(), write=False,
          work=None, log=print):
    """Returns the report rows. Changes nothing unless write is true."""
    rows = read_review(review, names_file)
    present = {top(r["original_path"]) for r in rows}
    for folder in (*folders, *skip):
        if folder not in present:
            sys.exit(f"ERROR: no folder '{folder}' in {review}")
    if folders:
        rows = [r for r in rows if top(r["original_path"]) in folders]

    log("Listing sites/ in Box")
    in_box = box_listing(box)
    if not in_box:
        sys.exit(f"ERROR: nothing in {box}/sites")
    log("Reading originals/")
    local = local_listing(originals)
    changed = changed_folders(in_box, local)

    results, eligible = [], defaultdict(list)
    for row in rows:
        name, folder = row["original_path"], top(row["original_path"])
        if not any(row[f] for f in TAGS):
            results.append(result(row, "nothing to do"))
        elif folder in skip:
            results.append(result(row, "skipped: --skip"))
        elif folder in changed:
            results.append(result(row, "skipped: folder changed since the last nightly run"))
        elif name not in in_box:
            results.append(result(row, "skipped: not in Box"))
        else:
            eligible[folder].append(row)

    try:
        if write:
            stamp = f"{datetime.now():%Y-%m-%d_%H%M%S}"
            replaced = f"{box.rstrip('/')}-replaced/{stamp}"
            with tempfile.TemporaryDirectory(dir=work) as scratch:
                for folder, wanted in sorted(eligible.items()):
                    if nightly_running():
                        results += [result(r, "skipped: the nightly run is going") for r in wanted]
                        continue
                    log(f"{folder}: {len(wanted)} photos")
                    expected = {p: h for p, h in in_box.items() if top(p) == folder}
                    write_folder(folder, wanted, box, expected, Path(scratch), replaced, results)
        else:
            flat = [r for wanted in eligible.values() for r in wanted]
            log(f"Reading the tags of {len(flat)} photos")
            tags = read_tags(originals, [r["original_path"] for r in flat])
            for row in flat:
                actions = decide(row, tags.get(row["original_path"], {}))
                results.append(result(row, "would write" if to_write(actions) else "nothing to do", actions))
    finally:
        results.sort(key=lambda r: r["original_path"])
        with open(report, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=REPORT)
            writer.writeheader()
            writer.writerows(results)
        summarise(results, changed, rows, in_box, folders, log)
    return results


def summarise(results, changed, rows, in_box, folders, log):
    log("")
    for status, n in Counter(r["status"] for r in results).most_common():
        log(f"{n:6}  {status}")
    for field in TAGS:
        counts = Counter(r[field] for r in results if r[field])
        log(f"{field:8}" + ", ".join(f"{n} {action}" for action, n in counts.most_common()))
    if changed:
        log("Folders that differ from originals/ (files that differ):")
        for folder, n in sorted(changed.items()):
            log(f"  {folder or '(top level)'}: {n}")
    listed = {r["original_path"] for r in rows}
    extra = [p for p in in_box if p not in listed and top(p) not in changed
             and (not folders or top(p) in folders)]
    log(f"Files in unchanged folders with no row in the review file: {len(extra)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("review", type=Path, help="review-metadata.csv")
    parser.add_argument("--write", action="store_true", help="update Box; without it, report only")
    parser.add_argument("--all", action="store_true", help="with --write: every site folder")
    parser.add_argument("--folder", action="append", default=[], help="only this site folder")
    parser.add_argument("--skip", action="append", default=[], help="leave this site folder alone")
    parser.add_argument("--originals", type=Path, default=Path("/mnt/images/LaosPhotos/originals"))
    parser.add_argument("--box", default="box:MMAP-Laos/SitePhotos", help="rclone path of SitePhotos")
    parser.add_argument("--names", type=Path, default=HERE / "mmap-names.toml")
    parser.add_argument("--report", type=Path, default=Path("apply-report.csv"))
    parser.add_argument("--work", type=Path, help="where to stage files; a temporary folder by default")
    args = parser.parse_args()
    if args.write and not (args.folder or args.all):
        sys.exit("ERROR: --write needs --folder or --all")
    if not args.originals.is_dir():
        sys.exit(f"ERROR: no folder {args.originals}")
    try:
        results = apply(args.review, args.originals, args.box, args.names, args.report,
                        args.folder, args.skip, args.write, args.work)
    except RuntimeError as error:
        sys.exit(f"ERROR: {error}")
    sys.exit(1 if any(r["status"].startswith("failed") for r in results) else 0)


if __name__ == "__main__":
    main()

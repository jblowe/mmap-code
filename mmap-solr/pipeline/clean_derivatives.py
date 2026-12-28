#!/usr/bin/env python3
"""
Moves leftover copies out of derivatives/.

When a photo is moved or its folder renamed in originals/, building derivatives
makes it at the new path and leaves the old one, so the catalog shows both. A
derivative with no original at its path that shows the same picture as one that
has an original is such a leftover (metadata is not compared). It is moved to derivatives-removed/,
under the same path, not deleted. Everything else stays, including anything
whose only original is under Old- or is gone.

Run after build_derivatives.sh:
    python3 clean_derivatives.py PHOTO_DIR [--dry-run]
"""

import argparse
import filecmp
import os
import sys
from pathlib import Path

from validate_database import identical_files, in_old_folder, is_image, match_originals, read_tree


def leftovers(photo_dir):
    """[(leftover, identical derivative that stays)], as paths as they are on disk."""
    disk = {"originals": {}, "derivatives": {}}
    files = {name: read_tree(photo_dir / name, disk[name])[0] for name in disk}

    def real(tree, path):
        return photo_dir / tree / disk[tree].get(path, path)

    def up_to_date(derivative, original):
        """Not waiting to be remade: see build_derivatives.sh."""
        try:
            return (os.stat(real("originals", original)).st_ctime
                    <= os.stat(real("derivatives", derivative)).st_mtime)
        except OSError:
            return False

    originals = {p: size for p, size in files["originals"].items() if not in_old_folder(p)}
    matched = match_originals(originals, files["derivatives"])[0]
    # not extra_maps/: the catalog never shows it, so a copy there does not replace one it does show
    keepers = {p: files["derivatives"][p] for p, original in matched.items()
               if not p.startswith("extra_maps/") and up_to_date(p, original)}
    orphans = {p: size for p, size in files["derivatives"].items()
               if p not in matched and is_image(p) and not in_old_folder(p)
               and not p.startswith("extra_maps/")}
    copies = identical_files(orphans, keepers, photo_dir / "derivatives", disk["derivatives"])
    return [(real("derivatives", p), real("derivatives", found[0]))
            for p, found in sorted(copies.items()) if found]


def move_aside(path, root, removed):
    """To the same place under removed, never over a different file; then drop emptied folders."""
    target = removed / path.relative_to(root)
    stem, suffix, n = target.stem, target.suffix, 1
    while target.exists() and not filecmp.cmp(path, target, shallow=False):
        n += 1
        target = target.with_name(f"{stem} ({n}){suffix}")
    target.parent.mkdir(parents=True, exist_ok=True)
    os.replace(path, target)
    folder = path.parent
    while folder != root:
        try:
            folder.rmdir()
        except OSError:         # not empty
            break
        folder = folder.parent


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("photo_dir", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="list the leftovers, move nothing")
    args = parser.parse_args()
    root, removed = args.photo_dir / "derivatives", args.photo_dir / "derivatives-removed"
    for folder in (args.photo_dir / "originals", root):
        if not folder.is_dir():
            sys.exit(f"ERROR: no folder {folder}")

    found = leftovers(args.photo_dir)
    for path, keeper in found:
        verb = "would move" if args.dry_run else "moving"
        line = f"{verb}: {path.relative_to(root)}  (same as {keeper.relative_to(root)})"
        print(line.encode("utf-8", "replace").decode("utf-8"))
        if not args.dry_run:
            move_aside(path, root, removed)
    done = "would be moved" if args.dry_run else "moved"
    print(f"{len(found):,} leftover copies {done} to {removed}")


if __name__ == "__main__":
    main()

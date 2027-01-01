#!/usr/bin/env python3
"""
Moves derivatives that no longer have an original out of derivatives/.

originals/ is a copy of Box sites/, and derivatives/ feeds the Site Catalog.
When a photo is deleted, moved, renamed or replaced under another name, building
derivatives makes what is new and leaves the old derivative, so the catalog
would go on showing it. Any derivative with no original at its path is moved to
derivatives-removed/, under the same path, not deleted.

Old-* and extra_maps/ in derivatives/ are left alone: the catalog shows neither.
Nothing is moved if originals/ holds no images, or if there is more to move than
--max-moves, as when originals/ is incomplete.

Run after build_derivatives.sh:
    python3 clean_derivatives.py PHOTO_DIR [--dry-run] [--max-moves N]
"""

import argparse
import filecmp
import os
import sys
from pathlib import Path

from validate_database import in_old_folder, is_image, match_originals, read_tree


def leftovers(photo_dir):
    """The derivatives with no original, as paths as they are on disk."""
    disk = {"originals": {}, "derivatives": {}}
    files = {name: read_tree(photo_dir / name, disk[name])[0] for name in disk}
    originals = {p: size for p, size in files["originals"].items() if not in_old_folder(p)}
    if not any(map(is_image, originals)):
        raise RuntimeError("originals/ holds no images")
    matched = match_originals(originals, files["derivatives"])[0]
    return [photo_dir / "derivatives" / disk["derivatives"].get(p, p)
            for p in sorted(files["derivatives"])
            if p not in matched and is_image(p) and not in_old_folder(p)
            and not p.startswith("extra_maps/")]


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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("photo_dir", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="list them, move nothing")
    parser.add_argument("--max-moves", type=int, default=1000, help="stop rather than move more than this")
    args = parser.parse_args(argv)
    root, removed = args.photo_dir / "derivatives", args.photo_dir / "derivatives-removed"
    for folder in (args.photo_dir / "originals", root):
        if not folder.is_dir():
            sys.exit(f"ERROR: no folder {folder}")

    try:
        found = leftovers(args.photo_dir)
    except RuntimeError as error:
        sys.exit(f"ERROR: {error}; nothing moved")
    if len(found) > args.max_moves and not args.dry_run:
        sys.exit(f"ERROR: {len(found):,} derivatives have no original, over the limit of "
                 f"{args.max_moves:,}; nothing moved. Check originals/, then raise --max-moves.")
    for path in found:
        line = f"{'would move' if args.dry_run else 'moving'}: {path.relative_to(root)}"
        print(line.encode("utf-8", "replace").decode("utf-8"))
        if not args.dry_run:
            move_aside(path, root, removed)
    done = "would be moved" if args.dry_run else "moved"
    print(f"{len(found):,} derivatives with no original {done} to {removed}")


if __name__ == "__main__":
    main()

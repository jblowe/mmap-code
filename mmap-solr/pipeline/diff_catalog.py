#!/usr/bin/env python3
"""
What changed between two Site Catalogs, site by site.

    python3 diff_catalog.py OLD.html NEW.html

Lists sites added and removed and, for each site that differs, changed fields
and the photos added, removed or moved to another folder. A plain diff of the
two files is unreadable: most of each is image links and encoded photo lists.
"""

import base64
import json
import re
import sys
from collections import Counter
from html import unescape
from pathlib import Path
from urllib.parse import unquote

CARD = '<div class="site-card"'
SHOWN = 8       # file names listed per folder


def text(fragment):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def photo(url):
    """'folder/file' below the site's folder, from an image link."""
    path = unquote(unescape(url)).split("/mmap-images/", 1)[-1]
    return path.split("/", 1)[-1]


def photos_of(card):
    """Every photo of a site: those on the page and those behind 'show all'."""
    urls = re.findall(r'<a href="([^"]*/mmap-images/[^"]*)"', card)
    for data in re.findall(r"showImgPopupB64\([^\n]*?, *(?:'|&#x27;)([A-Za-z0-9+/=]{40,})(?:'|&#x27;)", card):
        urls += [item.get("full") or item.get("thumb", "")
                 for item in json.loads(base64.b64decode(data))]
    return {photo(u) for u in urls if u}


def read(path):
    """({site name: (fields, photos)}, the text outside the site entries)"""
    page = Path(path).read_text(encoding="utf-8")
    parts = page.split(CARD)
    sites = {}
    for card in parts[1:]:
        title = re.search(r'<h2 class="site-title">(.*?)</h2>', card, re.S)
        name, n = text(title.group(1)) if title else "(no name)", 2
        while name in sites:
            name, n = f"{name.split(' #')[0]} #{n}", n + 1
        fields = Counter()
        for label, rest in re.findall(r"<th class='meta-label'>(.*?)</th>(.*?)</tr>", card, re.S):
            label = text(label).rstrip(":")
            cells = re.findall(r"<td class='meta-value'>(.*?)</td>", rest, re.S)
            for name_of, cell in zip((label, f"{label} comments"), cells):
                if text(cell):
                    fields[name_of, text(cell)] += 1
        sites[name] = (fields, photos_of(card))
    front = re.sub(r"generated on [\d: -]+", "", parts[0])
    return sites, [t for t in map(text, front.splitlines()) if t]


def listed(names):
    names = sorted(names)
    more = f", and {len(names) - SHOWN} more" if len(names) > SHOWN else ""
    return ", ".join(names[:SHOWN]) + more


def by_folder(photos):
    folders = {}
    for p in photos:
        folder, _, name = p.rpartition("/")
        folders.setdefault(folder, []).append(name)
    return sorted(folders.items())


def site_changes(old, new):
    lines = []
    for label in sorted({k for k, _ in (old[0] - new[0]) + (new[0] - old[0])}):
        was = "; ".join(v for k, v in (old[0] - new[0]).elements() if k == label)
        now = "; ".join(v for k, v in (new[0] - old[0]).elements() if k == label)
        lines.append(f"  {label}: '{was}' -> '{now}'")
    gone, came = old[1] - new[1], new[1] - old[1]
    moves = {}
    for path in sorted(gone):
        name = path.rpartition("/")[2]
        match = next((p for p in sorted(came) if p.rpartition("/")[2] == name), None)
        if match:
            gone, came = gone - {path}, came - {match}
            moves.setdefault((path.rpartition("/")[0], match.rpartition("/")[0]), []).append(name)
    for (source, target), names in sorted(moves.items()):
        lines.append(f"  moved {len(names)} from {source} to {target}: {listed(names)}")
    for sign, photos in (("+", came), ("-", gone)):
        lines += [f"  {sign}{len(names)} {folder}: {listed(names)}" for folder, names in by_folder(photos)]
    return lines


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__.strip())
    (old, old_front), (new, new_front) = read(sys.argv[1]), read(sys.argv[2])
    if not old or not new:
        sys.exit("ERROR: no site entries found")
    changed = {n: lines for n in sorted(old.keys() & new.keys()) if (lines := site_changes(old[n], new[n]))}
    count = lambda sites: sum(len(s[1]) for s in sites.values())
    print(f"Sites: {len(old)} -> {len(new)}   Photos: {count(old):,} -> {count(new):,}   "
          f"Sites changed: {len(changed)}")
    for title, names in (("Added", new.keys() - old.keys()), ("Removed", old.keys() - new.keys())):
        if names:
            print(f"\n{title} sites ({len(names)}):")
            for name in sorted(names):
                print(f"  {name} ({len((new if title == 'Added' else old)[name][1])} photos)")
    for name, lines in changed.items():
        print(f"\n{name}", *lines, sep="\n")
    before, after = Counter(old_front), Counter(new_front)
    if before != after:
        print("\nIntroduction and site lists:")
        for sign, lines in (("-", before - after), ("+", after - before)):
            for line in list(lines.elements())[:40]:
                print(f"  {sign} {line[:200]}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
names_to_toml.py - build mmap-names.toml from mmap-names.txt.

    python3 names_to_toml.py [mmap-names.txt [mmap-names.toml]]

The key is the first word of each line in upper case (it matches the name of
the photographer's folder); the value is the whole line, the full author name.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GENERATED = "# generated from "


def read_names(path):
    names = {}
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line:
            continue
        key = re.split(r"[\s:]+", line, maxsplit=1)[0].upper()
        if key in names:
            sys.exit(f"ERROR: two names start with {key} in {path}")
        names[key] = line
    return names


def main():
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "mmap-names.txt"
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else source.with_suffix(".toml")
    # a .toml without the "generated" heading has been edited by hand: leave it
    if target.exists() and not target.read_text(encoding="utf-8-sig").startswith(GENERATED):
        sys.exit(f"ERROR: {target} was edited by hand, so it is not rewritten. "
                 "Add names to it, and to the .txt, yourself.")
    names = read_names(source)
    # a JSON string is also a valid TOML basic string
    lines = [f"{GENERATED}{source.name} by names_to_toml.py; edit that file instead"]
    lines += [f"{json.dumps(k, ensure_ascii=False)} = {json.dumps(v, ensure_ascii=False)}"
              for k, v in names.items()]
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {len(names)} names to {target}")


if __name__ == "__main__":
    main()

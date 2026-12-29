#!/usr/bin/env python3
"""
Freeze the dropdown lists and the site list into build/data.json.

    python3 build_data.py                    # from the files in the repository
    python3 build_data.py --sites-from-db    # first refresh the site lists from tblSite

data/sites.csv (date, name) is in git. data/sites_gps.csv (date, name, lat, lon)
is not, because this repository is public and it says where the sites are.
"""
import argparse
import ast
import csv
import json
import os
import subprocess
import sys
import tomllib
from datetime import date
from pathlib import Path

from core import parse_sites_csv

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
NAMES = REPO / "photo-pipeline" / "mmap-names.toml"
CATALOG = REPO / "mmap-solr" / "pipeline" / "generate_site_catalog.py"
SITES = HERE / "data" / "sites.csv"
SITES_GPS = HERE / "data" / "sites_gps.csv"
# older spellings in IMAGE_TYPES, replaced by "Miscellaneous" and "Artifacts on site"
OBSOLETE = {"Misc", "Artifacts"}
QUERY = ('SELECT "Site_Date", "Site_Name", "Point_Y", "Point_X" FROM "tblSite" '
         'WHERE coalesce("Load_Status", \'\') <> \'invalid\' ORDER BY "Record_No"')


def subjects():
    """The IMAGE_TYPES labels, read without importing the catalog generator."""
    for node in ast.parse(CATALOG.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", "") == "IMAGE_TYPES":
            return [label for label, _ in ast.literal_eval(node.value) if label not in OBSOLETE]
    sys.exit(f"ERROR: IMAGE_TYPES not found in {CATALOG}")


def connect_string():
    if os.environ.get("CONNECT_STRING"):
        return os.environ["CONNECT_STRING"]
    local = REPO / "mmap-solr" / "update_mmap.local"
    out = subprocess.run(["bash", "-c", '. "$1"; printf %s "$CONNECT_STRING"', "-", str(local)],
                         capture_output=True, text=True).stdout
    return out or sys.exit("ERROR: set CONNECT_STRING")


def refresh_sites():
    try:
        import psycopg
    except ImportError:
        import psycopg2 as psycopg
    conn = psycopg.connect(connect_string())
    cur = conn.cursor()
    cur.execute("SET TRANSACTION READ ONLY")
    cur.execute(QUERY)
    rows = [dict(zip(("date", "name", "lat", "lon"), r)) for r in cur.fetchall()]
    conn.close()
    SITES_GPS.parent.mkdir(exist_ok=True)
    with open(SITES_GPS, "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(["date", "name", "lat", "lon"])
        out.writerows([r["date"], r["name"], r["lat"], r["lon"]] for r in rows)
    sites = parse_sites_csv(SITES_GPS)      # normalises the dates
    with open(SITES, "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(["date", "name"])
        out.writerows(sorted({(day, s["name"]) for day, found in sites.items() for s in found}))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--sites-from-db", action="store_true")
    parser.add_argument("--no-gps", action="store_true", help="leave positions out of data.json")
    args = parser.parse_args()
    if args.sites_from_db:
        refresh_sites()

    with open(NAMES, "rb") as f:
        authors = tomllib.load(f)
    sites = parse_sites_csv(SITES)
    if SITES_GPS.exists() and not args.no_gps:
        sites.update(parse_sites_csv(SITES_GPS))
    data = {"version": os.environ.get("APP_VERSION") or "dev",
            "built": date.today().isoformat(), "authors": authors,
            "subjects": subjects(), "sites": sites}
    out = HERE / "build" / "data.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{out}: {len(authors)} authors, {len(data['subjects'])} subjects, "
          f"{sum(map(len, sites.values()))} sites on {len(sites)} dates")


if __name__ == "__main__":
    main()

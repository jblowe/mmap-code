#!/bin/bash -x
#
# nightly update of mmap resources. Runs on EC2 and on a laptop.
#
# Usage:
#   ./update_mmap.sh              # the whole pipeline
#   ./update_mmap.sh --dry-run    # only report what the tablet load would do
#   ./update_mmap.sh --validate   # only check the data; writes reports/validation.md and .txt
#
# Both places are meant to update the LIVE database. To get localhost up to date,
# restore the live database to it by hand.
#
# Folder defaults depend on where it runs (EC2 if /mnt/images exists). PHOTO_DIR,
# GIS_DIR and CATALOG_TARGET can be overridden in the environment. CONNECT_STRING
# has no default off EC2. Set it, and anything else local, in update_mmap.local
# beside this script (not in git), with the password in ~/.pgpass:
#   CONNECT_STRING=${CONNECT_STRING:-"postgresql://user@host:port/mmap?sslmode=require"}
#   GIS_DIR=${GIS_DIR:-$HOME/somewhere/with/tablet/exports}
#
cd "$(dirname "$0")" || exit 1

if [[ -f /home/ubuntu/.profile ]]; then source /home/ubuntu/.profile; fi
# cron is not a login shell, and the Postgres library is only in this venv
if [[ -f /home/ubuntu/venv/bin/activate ]]; then source /home/ubuntu/venv/bin/activate; fi
if [[ -f update_mmap.local ]]; then source ./update_mmap.local; fi

if [[ -d /mnt/images ]]; then
  PHOTO_DIR=${PHOTO_DIR:-/mnt/images/LaosPhotos}
  GIS_DIR=${GIS_DIR:-/mnt/images/MMAP_GIS_data}
  CATALOG_TARGET=${CATALOG_TARGET:-aws}
else
  PHOTO_DIR=${PHOTO_DIR:-$HOME/image_repos/LaosPhotos}
  GIS_DIR=${GIS_DIR:-$HOME/image_repos/MMAP_GIS_data}
  CATALOG_TARGET=${CATALOG_TARGET:-local}
fi

if [[ -z "$CONNECT_STRING" ]]; then
  echo "set CONNECT_STRING in the environment or in update_mmap.local"
  exit 1
fi
# the reload scripts read it from the environment
export CONNECT_STRING

validate() {
  python3 pipeline/validate_database.py "$PHOTO_DIR" --photo-list mmap-site-photos.csv --out reports
}

if [[ "$1" == "--dry-run" ]]; then
  ./pipeline/load_tablet_gis.sh "$GIS_DIR" "$CONNECT_STRING" pipeline/tablet_to_postgres_columns.csv --dry-run
  exit
elif [[ "$1" == "--validate" ]]; then
  validate
  exit
elif [[ -n "$1" ]]; then
  echo "unknown option: $1"
  exit 2
fi

# update derivatives
time ./pipeline/build_derivatives.sh "${PHOTO_DIR}/originals" "${PHOTO_DIR}/derivatives" >> mmap-derivatives.txt 2>&1

# move aside derivatives left behind by moved or renamed originals
time python3 pipeline/clean_derivatives.py "${PHOTO_DIR}" >> mmap-derivatives.txt 2>&1

# load tablet records into postgres, one export file at a time
time ./pipeline/load_tablet_gis.sh "$GIS_DIR" "$CONNECT_STRING" pipeline/tablet_to_postgres_columns.csv 2>&1 | tee -a mmap-loadpostgres.txt

# reload artifacts solr core
time ./pipeline/reload_artifacts_core.sh mmap >> mmap-reload-artifacts.txt 2>&1

# reload sites solr core
time ./pipeline/reload_sites_core.sh "${PHOTO_DIR}/derivatives" >> mmap-reload-sites.txt 2>&1

# regenerate site catalog, but leave it in the runtime directory
python3 pipeline/export_stories.py "$CONNECT_STRING" > mmap-stories.json
python pipeline/generate_site_catalog.py mmap-sites.csv "$CATALOG_TARGET" mmap-stories.json > site_report.html

# report inconsistencies in the data, to reports/validation.md and .txt
validate

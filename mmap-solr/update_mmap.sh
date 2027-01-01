#!/bin/bash
#
# nightly update of mmap resources. Runs on EC2 and on a laptop.
#
# Usage:
#   ./update_mmap.sh              # the whole pipeline
#   ./update_mmap.sh --dry-run    # only report what the tablet load would do
#   ./update_mmap.sh --validate   # only check the data; writes reports/site_photo_and_database_review_<date>.*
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

# the reports are also copied here, on EC2; set REPORTS_BOX empty to leave that out
if [[ -d /mnt/images ]]; then
  REPORTS_BOX=${REPORTS_BOX-"box:MMAP-Laos/MMAP/Luang Prabang/MMAP2026/MMAP2026-2027team"}
fi

validate() {
  python3 pipeline/validate_database.py "$PHOTO_DIR" --photo-list mmap-site-photos.csv --out reports \
    ${REPORTS_BOX:+--publish "$REPORTS_BOX"}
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

# Progress goes to the screen, one timestamped line per step; each step's own
# output goes to the log file named beside it.
log() { printf '%s  %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }

duration() { # seconds -> 45s, 3m 07s, 1h 02m 05s
  if (( $1 >= 3600 )); then printf '%dh %02dm %02ds' $(($1 / 3600)) $(($1 % 3600 / 60)) $(($1 % 60))
  elif (( $1 >= 60 )); then printf '%dm %02ds' $(($1 / 60)) $(($1 % 60))
  else printf '%ds' "$1"; fi
}

FAILED=0
step() { # "what it does" function
  log "$1"
  local start=$SECONDS status
  "$2"
  status=$?
  if (( status == 0 )); then
    log "    done in $(duration $((SECONDS - start)))"
  else
    FAILED=$((FAILED + 1))
    log "    FAILED (exit $status) after $(duration $((SECONDS - start)))"
  fi
  return $status
}

derivatives() {
  ./pipeline/build_derivatives.sh "${PHOTO_DIR}/originals" "${PHOTO_DIR}/derivatives" >> mmap-derivatives.txt 2>&1
}

clean() {
  python3 pipeline/clean_derivatives.py "${PHOTO_DIR}" >> mmap-derivatives.txt 2>&1
}

tablet_load() {
  local run status
  run=$(mktemp)
  ./pipeline/load_tablet_gis.sh "$GIS_DIR" "$CONNECT_STRING" pipeline/tablet_to_postgres_columns.csv > "$run" 2>&1
  status=$?
  cat "$run" >> mmap-loadpostgres.txt
  # on screen: what changed and the totals, without the warnings and ignored records
  grep -v -e '^WARNING' -e '^ignored' "$run" | sed 's/^/    /'
  rm -f "$run"
  return $status
}

artifacts_core() {
  ./pipeline/reload_artifacts_core.sh mmap >> mmap-reload-artifacts.txt 2>&1
}

sites_core() {
  ./pipeline/reload_sites_core.sh "${PHOTO_DIR}/derivatives" >> mmap-reload-sites.txt 2>&1
}

stories() {
  python3 pipeline/export_stories.py "$CONNECT_STRING" > mmap-stories.json
}

catalog() { # left in the runtime directory
  python pipeline/generate_site_catalog.py mmap-sites.csv "$CATALOG_TARGET" mmap-stories.json "${PHOTO_DIR}/derivatives" > site_report.html
}

catalog_pdf() {
  python3 pipeline/make_catalog_pdf.py site_report.html "${PHOTO_DIR}/derivatives" site_report.pdf
}

log "update_mmap starting (catalog target: $CATALOG_TARGET)"

step "Building photo derivatives (mmap-derivatives.txt)" derivatives
step "Moving aside derivatives of moved or renamed originals (mmap-derivatives.txt)" clean
step "Loading tablet records into the database (mmap-loadpostgres.txt)" tablet_load
step "Reloading the artifacts search index (mmap-reload-artifacts.txt)" artifacts_core
step "Reloading the sites search index (mmap-reload-sites.txt)" sites_core
step "Exporting village stories (mmap-stories.json)" stories
step "Generating the Site Catalog (site_report.html)" catalog
step "Printing the Site Catalog (site_report.pdf)" catalog_pdf
# report inconsistencies in the data
step "Validating the data (reports/site_photo_and_database_review_<date>.*)" validate
status=$?

log "update_mmap finished in $(duration $SECONDS), steps failed: $FAILED"
exit $status

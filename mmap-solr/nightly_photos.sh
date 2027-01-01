#!/bin/bash
#
# nightly photo run: copy classified photos from the users' Box folders into
# sites/, bring originals/ up to date, and write
# reports/site_photo_activity_<date>.md and .txt.
# Runs on EC2; run it before update_mmap.sh, which makes the derivatives.
#
# Usage:
#   ./nightly_photos.sh              # do it
#   ./nightly_photos.sh --dry-run    # only report what would be done
#
# Settings are as for update_mmap.sh (CONNECT_STRING, PHOTO_DIR, and
# update_mmap.local). BOX is the rclone path of SitePhotos.
#
cd "$(dirname "$0")" || exit 1

if [[ -f /home/ubuntu/.profile ]]; then source /home/ubuntu/.profile; fi
if [[ -f /home/ubuntu/venv/bin/activate ]]; then source /home/ubuntu/venv/bin/activate; fi
if [[ -f update_mmap.local ]]; then source ./update_mmap.local; fi

PHOTO_DIR=${PHOTO_DIR:-/mnt/images/LaosPhotos}
BOX=${BOX:-box:MMAP-Laos/SitePhotos}

if [[ -z "$CONNECT_STRING" ]]; then
  echo "set CONNECT_STRING in the environment or in update_mmap.local"
  exit 1
fi
export CONNECT_STRING

# the reports are also copied here, on EC2; set REPORTS_BOX empty to leave that out
if [[ -d /mnt/images ]]; then
  REPORTS_BOX=${REPORTS_BOX-"box:MMAP-Laos/MMAP/Luang Prabang/MMAP2026/MMAP2026-2027team"}
fi

# never two at once
if command -v flock >/dev/null; then
  exec 9>/tmp/nightly_photos.lock
  flock -n 9 || { echo "nightly_photos is already running"; exit 1; }
fi

printf '%s  nightly_photos starting\n' "$(date '+%Y-%m-%d %H:%M:%S')"
python3 pipeline/nightly_photos.py "$PHOTO_DIR" --box "$BOX" --out reports ${REPORTS_BOX:+--publish "$REPORTS_BOX"} "$@"
status=$?
printf '%s  nightly_photos finished (exit %s)\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$status"
exit $status

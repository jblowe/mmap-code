#!/bin/bash
# usage: load_tablet_gis.sh CSV_FILE_OR_FOLDER CONNECT_STRING MAPPING.csv [--dry-run]
exec python3 "$(dirname "$0")/load_tablet_sites.py" "$@"

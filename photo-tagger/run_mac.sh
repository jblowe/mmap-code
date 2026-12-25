#!/usr/bin/env bash
# Try the tagger on a Mac. Needs Python 3.11+ and ExifTool (brew install exiftool).
#   ./run_mac.sh [photos or folders...]
set -e
here="$(cd "$(dirname "$0")" && pwd)"
python=python3
if ! $python -c 'import PySide6' 2>/dev/null; then
  [[ -d "$here/.venv" ]] || python3 -m venv "$here/.venv"
  python="$here/.venv/bin/python"
  $python -m pip install -q -r "$here/requirements.txt"
fi
$python "$here/build_data.py"
exec $python "$here/app.py" "$@"

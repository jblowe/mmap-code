#!/usr/bin/env bash
#
# rename_site_folders.sh - rename photo folders to match the revised tblSite names.
#
# Usage:
#   ./rename_site_folders.sh TOPDIR           # dry run: only show what would happen
#   ./rename_site_folders.sh --apply TOPDIR   # do the renames
#
# TOPDIR is any directory above the site folders, e.g.
#   ~/image_repos/LaosPhotos       (MacBook)
#   /mnt/images/LaosPhotos         (EC2)
#
# Renames folders called "YYYY_MM_DD <old name>" (or YYYY-MM-DD), keeping the date,
# and undated folders called "<old name>" directly inside missing_site_name/.
# Never overwrites: if the new name already exists the folder is skipped.
# Safe to run more than once. With --apply, a log is written to the current directory.
#
# Works with bash 3.2 (macOS) and later.

set -u

APPLY=0
if [[ "${1:-}" == "--apply" ]]; then
  APPLY=1
  shift
fi
TOP="${1:-}"
if [[ $# -ne 1 || ! -d "$TOP" ]]; then
  echo "Usage: $0 [--apply] TOPDIR" >&2
  exit 2
fi

# Sets NEW to the replacement for a folder's site name, or returns 1.
new_name() {
  case "$1" in
    # --- renamed in tblSite ---
    "Ban Hadkor") NEW="Ban Had Kor" ;;
    "Ban Hadya") NEW="Ban Had Ya" ;;
    "Ban Hat Sangou") NEW="Ban Hat Sang Ou" ;;
    "Ban Huaykor") NEW="Ban Huay Kor" ;;
    "Ban Lesivilay") NEW="Ban Le Sivilay" ;;
    "Ban Phanom-near") NEW="Ban Pha Nom-near" ;;
    "Ban Phonsawaad") NEW="Ban Phon Sa Waad" ;;
    "Ban Sanghai") NEW="Ban Sang Hai" ;;
    "Ban Sanghai - near") NEW="Ban Sang Hai - near" ;;
    "Ban Sanghai East [Phu Saithong]" | "Ban Sanghai East - Phu Saithong") NEW="Ban Sang Hai East [Phu Sai Thong]" ;;
    "Ban Sopchek") NEW="Ban Sop Chek" ;;
    "Ban Vieng Sawan - near TVTL") NEW="Ban Viengsawan - near TVTL" ;;
    "Phokang mountain" | "Phokang Mountain") NEW="Pho Kang mountain" ;;
    "Phuseesied Cave") NEW="Phu See Sied Cave" ;;
    "SaNam Nor Chong Thor") NEW="Sa Nam Nor Chong Thor" ;;
    "Suan Bangon Duangdala") NEW="Suan Bang On Duang Da La" ;;
    "Tham Pageo 1") NEW="Tham Pa Geo 1" ;;
    "Tham Pageo 2") NEW="Tham Pa Geo 2" ;;
    "Tham Pakeng") NEW="Tham Pa Keng" ;;
    "Tham Phavieng 1") NEW="Tham Pha Vieng 1" ;;
    "Tham Phavieng 2") NEW="Tham Pha Vieng 2" ;;
    "Tham Phouphathoon") NEW="Tham Phou Pha Thoon" ;;
    "Tham Saking") NEW="Tham Sa King" ;;
    "Tham Talo") NEW="Tham Ta Lo" ;;
    "Wat Hangkao") NEW="Wat Hang Kao" ;;
    # --- folder spellings that never matched the database ---
    "Seuang River at Ban Na Pho") NEW="Seaung river at Ban Nah Pho" ;;
    "Pha Tad Kae ComPlex") NEW="Pha Tad Kae Cave Complex" ;;
    "Pha Xot Rockshelter") NEW="Pha Xot Rock shelter" ;;
    # --- confirmed by hand ---
    "Ban Huangkor") NEW="Ban Huay Kor" ;;
    "Ban Sanghai East") NEW="Ban Sang Hai East [Phu Sai Thong]" ;;
    "Tham Pha Lum") NEW="Tham Pha Noi Lum" ;;
    "Pha Xot Rockshelter 2") NEW="Pha Xot 02" ;;
    *) return 1 ;;
  esac
}

LOG="rename_site_folders_$(date +%Y%m%d_%H%M%S).tsv"
DATED='^([0-9]{4}[-_][0-9]{2}[-_][0-9]{2} +)(.*)$'
renamed=0
skipped=0

# -depth: children are handled before their parents, so paths stay valid
while IFS= read -r -d '' dir; do
  parent=$(dirname "$dir")
  base=$(basename "$dir")
  if [[ "$base" =~ $DATED ]]; then
    prefix="${BASH_REMATCH[1]}"
    site="${BASH_REMATCH[2]}"
  elif [[ "$(basename "$parent")" == "missing_site_name" ]]; then
    prefix=""
    site="$base"
  else
    continue
  fi
  new_name "$site" || continue
  target="$parent/$prefix$NEW"

  # "-ef": same folder under a different capitalisation (case-insensitive disks)
  if [[ -e "$target" && ! "$target" -ef "$dir" ]]; then
    echo "SKIPPED, already exists: $target  (left $dir)" >&2
    skipped=$((skipped + 1))
    continue
  fi

  if [[ $APPLY -eq 1 ]]; then
    if [[ -e "$target" ]]; then
      mv -- "$dir" "$dir.renaming" && mv -- "$dir.renaming" "$target"
    else
      mv -- "$dir" "$target"
    fi || { echo "FAILED: $dir" >&2; skipped=$((skipped + 1)); continue; }
    printf '%s\t%s\n' "$dir" "$target" >> "$LOG"
    echo "renamed: $dir -> $prefix$NEW"
  else
    echo "would rename: $dir -> $prefix$NEW"
  fi
  renamed=$((renamed + 1))
done < <(find "${TOP%/}" -depth -type d -print0)

if [[ $APPLY -eq 1 ]]; then
  echo "$renamed folder(s) renamed, $skipped skipped."
  [[ $renamed -gt 0 ]] && echo "Log: $LOG"
else
  echo "Dry run: $renamed folder(s) would be renamed, $skipped skipped. Use --apply to do it."
fi
[[ $skipped -eq 0 ]]

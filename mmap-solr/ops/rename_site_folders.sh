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
# 1. Renames folders called "YYYY_MM_DD <old name>" (or YYYY-MM-DD), keeping the date,
#    and undated folders called "<old name>" directly inside missing_site_name/.
# 2. Makes the few renames and file moves already made by hand on EC2, so that a
#    sync from the drive keeps them.
# 3. Moves each missing_site_name/<site> folder whose site is known up a level, to
#    "YYYY_MM_DD <site>", using Site_Date in tblSite. If that folder is already
#    there, the files are moved into it.
# Never overwrites: if the new name already exists the folder or file is skipped.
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
    "SaNam Nor Chong Thor" | "Sa Nam Nor Chong Thor") NEW="Sanam Nor Chong Thor" ;;
    "Suan Bang On Duang Da La") NEW="Suan Bangon Duangdala" ;;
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
    # --- missing_site_name, as renamed on EC2 ---
    "Tham Hua Phu") NEW="Tham Huay Phu" ;;
    *) return 1 ;;
  esac
}

# Renames of whole folder names (date included), as made on EC2.
new_folder() {
  case "$1" in
    "2025_12_30 Tham Kheo") NEW="2025_12_30 Tham Kheo (revisited 2025)" ;;
    "2005_03_20 Phou That") NEW="2005_03_19 Phou That" ;;
    *) return 1 ;;
  esac
}

# Sets DAY to the Site_Date of a site found in missing_site_name/, or returns 1.
site_day() {
  case "$1" in
    "Ban Had Ya") DAY=2005_04_09 ;;
    "Ban Khia Luang") DAY=2005_04_05 ;;
    "Ban Phon Sa Waad") DAY=2005_03_26 ;;
    "Ban Thin") DAY=2005_04_06 ;;
    "Ban Viengsawan - near TVTL") DAY=2005_03_19 ;;
    "Neup Hin Ban Kok Waan") DAY=2005_03_22 ;;
    "Ou Swidden") DAY=2005_03_21 ;;
    "Phra Cave") DAY=2005_03_23 ;;
    "Phu Soi 1") DAY=2005_04_08 ;;
    "Seaung river at Ban Nah Pho") DAY=2005_03_31 ;;
    "Tham Ngiew") DAY=2005_04_08 ;;
    "Tham Pha Vieng 1") DAY=2005_03_24 ;;
    "Tham Pha Vieng 2") DAY=2005_03_24 ;;
    "Tiger Cave") DAY=2005_03_29 ;;
    *) return 1 ;;
  esac
}

LOG="rename_site_folders_$(date +%Y%m%d_%H%M%S).tsv"
DATED='^([0-9]{4}[-_][0-9]{2}[-_][0-9]{2} +)(.*)$'
renamed=0
skipped=0

done_one() { # from to
  if [[ $APPLY -eq 1 ]]; then
    printf '%s\t%s\n' "$1" "$2" >> "$LOG"
    echo "moved: $1 -> $2"
  else
    echo "would move: $1 -> $2"
  fi
  renamed=$((renamed + 1))
}

skip() {
  echo "SKIPPED, $1" >&2
  skipped=$((skipped + 1))
}

move() { # from to (a folder or a file)
  # "-ef": same folder under a different capitalisation (case-insensitive disks)
  if [[ -e "$2" && ! "$2" -ef "$1" ]]; then
    skip "already exists: $2  (left $1)"
    return
  fi
  if [[ $APPLY -eq 1 ]]; then
    if [[ -e "$2" ]]; then
      mv -- "$1" "$1.renaming" && mv -- "$1.renaming" "$2"
    else
      mv -- "$1" "$2"
    fi || { skip "FAILED: $1"; return; }
  fi
  done_one "$1" "$2"
}

# folders that hold the site folders: whole-folder renames apply only in these
site_root() {
  case "$(basename "$1")" in
    "site photos" | originals | derivatives | sites) return 0 ;;
    *) return 1 ;;
  esac
}

# 1 and 2. renames. -depth: children are handled before their parents, so paths stay valid
while IFS= read -r -d '' dir; do
  parent=$(dirname "$dir")
  base=$(basename "$dir")
  if site_root "$parent" && new_folder "$base"; then
    move "$dir" "$parent/$NEW"
    continue
  fi
  if [[ "$base" =~ $DATED ]]; then
    prefix="${BASH_REMATCH[1]}"
    site="${BASH_REMATCH[2]}"
  elif [[ "$(basename "$parent")" == "missing_site_name" ]]; then
    prefix=""
    site="$base"
    # these are renamed as they are moved, below
    if new_name "$site"; then site_day "$NEW" && continue; else site_day "$site" && continue; fi
  else
    continue
  fi
  new_name "$site" || continue
  [[ "$base" == "$prefix$NEW" ]] && continue
  move "$dir" "$parent/$prefix$NEW"
done < <(find "${TOP%/}" -depth -type d -print0)

# 2. single files moved on EC2
while IFS= read -r -d '' file; do
  dir=$(dirname "$file")
  [[ "$(basename "$(dirname "$dir")")" == sites ]] && continue    # Box has no Action-process
  [[ $APPLY -eq 1 ]] && mkdir -p -- "$dir/Action-process"
  move "$file" "$dir/Action-process/$(basename "$file")"
done < <(find "${TOP%/}" -type f -path "*/2005_04_01 Pha Kaew Cave 2/IMG_0488.JPG" -print0)

# 3. out of missing_site_name/
while IFS= read -r -d '' dir; do
  base=$(basename "$dir")
  if new_name "$base"; then site="$NEW"; else site="$base"; fi
  site_day "$site" || continue
  top=$(dirname "$(dirname "$dir")")
  target="$top/$DAY $site"
  if [[ ! -e "$target" ]]; then
    move "$dir" "$target"
    continue
  fi
  # the dated folder is there already: move the files into it, one by one
  while IFS= read -r -d '' file; do
    to="$target/${file#"$dir"/}"
    [[ $APPLY -eq 1 ]] && mkdir -p -- "$(dirname "$to")"
    move "$file" "$to"
  done < <(find "$dir" -type f ! -name .DS_Store ! -name Thumbs.db -print0)
  # remove what is now empty; anything left keeps its folder
  [[ $APPLY -eq 1 ]] && find "$dir" -depth -type d -empty -delete
done < <(find "${TOP%/}" -type d -path "*/missing_site_name/*" ! -path "*/missing_site_name/*/*" -print0)

if [[ $APPLY -eq 1 ]]; then
  echo "$renamed renamed or moved, $skipped skipped."
  [[ $renamed -gt 0 ]] && echo "Log: $LOG"
else
  echo "Dry run: $renamed would be renamed or moved, $skipped skipped. Use --apply to do it."
fi
[[ $skipped -eq 0 ]]

#!/bin/bash
# Make a release of the photo tagger, and bring its installer to this computer and Box.
#
#   ./release.sh patch|minor|major   GitHub builds and publishes; then as "fetch"
#   ./release.sh fetch               download the newest release to ~/Downloads and Box
#   ./release.sh next patch|minor|major   only print the next version number
#
# Versions are git tags, photo-tagger-vX.Y.Z. Set BOX_TOOLS to copy somewhere else.
set -euo pipefail
cd "$(dirname "$0")/.."

PREFIX=photo-tagger-v
WORKFLOW=photo-tagger.yml
DOWNLOADS="${DOWNLOADS:-$HOME/Downloads}"
BOX_TOOLS="${BOX_TOOLS:-$HOME/Library/CloudStorage/Box-Box/MMAP-Laos/Tools}"
# what goes into the installer
SOURCES=(photo-tagger photo-pipeline/mmap-names.toml
         mmap-solr/pipeline/generate_site_catalog.py .github/workflows/$WORKFLOW)

die() { echo "ERROR: $*" >&2; exit 1; }

current() {     # the highest version tagged so far
    git tag -l "${PREFIX}*" | sed "s/^$PREFIX//" | grep -E '^[0-9]+\.[0-9]+\.[0-9]+$' |
        sort -t. -k1,1n -k2,2n -k3,3n | tail -1
}

next() {
    local major minor patch
    IFS=. read -r major minor patch <<<"$(current)"
    [ -n "${patch:-}" ] || die "no ${PREFIX}X.Y.Z tag to count from"
    case "$1" in
        major) echo "$((major + 1)).0.0" ;;
        minor) echo "$major.$((minor + 1)).0" ;;
        patch) echo "$major.$minor.$((patch + 1))" ;;
        *) die "say patch, minor or major" ;;
    esac
}

put() {         # copy $1 into the folder $2, never over a different file
    local to="$2/$(basename "$1")"
    [ -d "$2" ] || die "no folder $2 (is Box running?)"
    if [ -e "$to" ]; then
        cmp -s "$1" "$to" || die "$to exists and is different; move it and run fetch again"
        echo "already there: $to"
    else
        cp "$1" "$to"
        echo "copied to $to"
    fi
}

fetch() {
    git fetch -q --tags origin
    local version tag name digest
    version=$(current)
    tag="$PREFIX$version"
    name="MMAPPhotoTagger-$version-setup.exe"
    digest=$(gh release view "$tag" --json assets \
        --jq ".assets[] | select(.name == \"$name\") | .digest") ||
        die "there is no release of $version to download"
    [ -n "$digest" ] || die "the release $tag has no $name"
    scratch=$(mktemp -d)
    trap 'rm -rf "$scratch"' EXIT
    gh release download "$tag" --pattern "$name" --dir "$scratch"
    [ "sha256:$(shasum -a 256 "$scratch/$name" | cut -d' ' -f1)" = "$digest" ] ||
        die "the download does not match what GitHub published"
    put "$scratch/$name" "$DOWNLOADS"
    put "$scratch/$name" "$BOX_TOOLS"
}

last_run() {    # the newest run that was started by hand
    gh run list --workflow $WORKFLOW --event workflow_dispatch --limit 1 \
        --json databaseId --jq '.[0].databaseId // 0'
}

release() {
    local bump=$1 version answer before run
    [ -d "$BOX_TOOLS" ] || die "no folder $BOX_TOOLS (is Box running?)"
    git fetch -q --tags origin
    [ "$(git branch --show-current)" = main ] || die "switch to main first"
    [ -z "$(git status --porcelain -- "${SOURCES[@]}")" ] ||
        die "commit these first:"$'\n'"$(git status --short -- "${SOURCES[@]}")"
    [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] ||
        die "main differs from GitHub: push or pull first"
    [ -z "$(git tag --points-at HEAD -l "${PREFIX}*")" ] ||
        die "this commit is already $(git tag --points-at HEAD -l "${PREFIX}*")"
    version=$(next "$bump")
    echo "Changes since $(current):"
    git log --format='  %s' "$PREFIX$(current)..HEAD" -- "${SOURCES[@]}"
    read -r -p "Release $version ($bump)? [y/N] " answer
    [ "$answer" = y ] || die "nothing released"
    before=$(last_run)
    gh workflow run $WORKFLOW --ref main -f bump="$bump"
    echo "Waiting for GitHub (a few minutes)…"
    run=$before
    for _ in $(seq 30); do
        sleep 4
        run=$(last_run)
        [ "$run" != "$before" ] && break
    done
    [ "$run" != "$before" ] || die "the build did not start; see GitHub Actions"
    gh run watch "$run" --exit-status >/dev/null ||
        die "the build failed: gh run view $run --log-failed"
    fetch
}

case "${1:-}" in
    patch | minor | major) release "$1" ;;
    fetch) fetch ;;
    next) next "${2:-}" ;;
    *) sed -n '2,9s/^# \{0,1\}//p' "$0"; exit 1 ;;
esac

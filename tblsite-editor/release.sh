#!/bin/bash
# Make a release of tblsite-editor. There is nothing to build.
#
#   ./release.sh patch|minor|major        number, tag and publish the release
#   ./release.sh next patch|minor|major   only print the next version number
#
# Versions are git tags, tblsite-editor-vX.Y.Z. The number is also written to
# the file VERSION, which the app shows at the foot of each page.
set -euo pipefail
cd "$(dirname "$0")/.."

PREFIX=tblsite-editor-v
APP=tblsite-editor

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

release() {
    local bump=$1 version answer changes tag
    command -v gh >/dev/null || die "the GitHub command line, gh, is needed"
    git fetch -q --tags origin
    [ "$(git branch --show-current)" = main ] || die "switch to main first"
    [ -z "$(git status --porcelain -- $APP)" ] ||
        die "commit these first:"$'\n'"$(git status --short -- $APP)"
    [ -z "$(git diff --cached --name-only)" ] || die "something else is staged; commit or unstage it"
    [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] ||
        die "main differs from GitHub: push or pull first"
    version=$(next "$bump")
    tag="$PREFIX$version"
    changes=$(git log --format='- %s' "$PREFIX$(current)..HEAD" -- $APP)
    [ -n "$changes" ] || die "nothing has changed since $(current)"
    (cd $APP && PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider tests) ||
        die "the tests failed"
    echo "Changes since $(current):"
    echo "$changes"
    read -r -p "Release $version ($bump)? [y/N] " answer
    [ "$answer" = y ] || die "nothing released"
    echo "$version" > $APP/VERSION
    git commit -q -m "tblsite-editor: release $version" -- $APP/VERSION
    git tag "$tag"
    git push -q --atomic origin main "$tag"
    gh release create "$tag" --verify-tag --latest=false \
        --title "tblsite-editor $version" --notes "$changes"
    echo "Released $version. To put it on the server, run there:"
    echo "  git -C ~/mmap-code pull && touch ~/mmap-code/tblsite-editor/app.wsgi"
}

case "${1:-}" in
    patch | minor | major) release "$1" ;;
    next) next "${2:-}" ;;
    *) sed -n '2,8s/^# \{0,1\}//p' "$0"; exit 1 ;;
esac

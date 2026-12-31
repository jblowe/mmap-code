#!/bin/bash
# Make a release of pg-editor. There is nothing to build.
#
#   ./release.sh patch|minor|major        number, tag and publish the release
#                                         (the first one is the number in VERSION)
#   ./release.sh next patch|minor|major   only print the next version number
#
# Versions are git tags, pg-editor-vX.Y.Z. The number is also written to
# the file VERSION, which the app shows at the foot of each page.
set -euo pipefail
SELF="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
cd "$(dirname "$0")/.."

PREFIX=pg-editor-v
APP=pg-editor

die() { echo "ERROR: $*" >&2; exit 1; }

current() {     # the highest version tagged so far
    git tag -l "${PREFIX}*" | sed "s/^$PREFIX//" | { grep -E '^[0-9]+\.[0-9]+\.[0-9]+$' || true; } |      # none yet is not an error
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
    local bump=$1 version previous answer changes tag
    command -v gh >/dev/null || die "the GitHub command line, gh, is needed"
    git fetch -q --tags origin
    [ "$(git branch --show-current)" = main ] || die "switch to main first"
    [ -z "$(git status --porcelain -- $APP)" ] ||
        die "commit these first:"$'\n'"$(git status --short -- $APP)"
    [ -z "$(git diff --cached --name-only)" ] || die "something else is staged; commit or unstage it"
    [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] ||
        die "main differs from GitHub: push or pull first"
    previous=$(current)
    if [ -n "$previous" ]; then
        version=$(next "$bump")
        changes=$(git log --format='- %s' "$PREFIX$previous..HEAD" -- $APP)
        [ -n "$changes" ] || die "nothing has changed since $previous"
    else            # the first release is the number already in VERSION
        version=$(cat $APP/VERSION)
        changes="- first release"
    fi
    tag="$PREFIX$version"
    (cd $APP && PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider tests) ||
        die "the tests failed"
    echo "Changes since ${previous:-the start}:"
    echo "$changes"
    read -r -p "Release $version ($bump)? [y/N] " answer
    [ "$answer" = y ] || die "nothing released"
    echo "$version" > $APP/VERSION
    git diff --quiet HEAD -- $APP/VERSION ||
        git commit -q -m "pg-editor: release $version" -- $APP/VERSION
    git tag "$tag"
    git push -q --atomic origin main "$tag"
    gh release create "$tag" --verify-tag --latest=false \
        --title "pg-editor $version" --notes "$changes"
    echo "Released $version. To put it on the server, run there:"
    echo "  git -C ~/mmap-code pull && touch ~/mmap-code/pg-editor/app.wsgi"
}

case "${1:-}" in
    patch | minor | major) release "$1" ;;
    next) if [ -n "$(current)" ]; then next "${2:-}"; else cat $APP/VERSION; fi ;;
    *) sed -n '2,9s/^# \{0,1\}//p' "$SELF"; exit 1 ;;
esac

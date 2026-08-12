#!/usr/bin/env bash
#
# bump-version.sh — bump VERSION and append a CHANGELOG entry.
#
# Usage:
#   bash scripts/bump-version.sh patch          # bump only
#   bash scripts/bump-version.sh minor "msg"    # bump + changelog entry
#   bash scripts/bump-version.sh major "msg"
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$REPO_ROOT"

part="${1:-patch}"
message="${2:-}"

case "$part" in
  patch|minor|major) ;;
  *) echo "usage: bump-version.sh {patch|minor|major} [changelog message]" >&2; exit 1 ;;
esac

old="$(cat VERSION)"
IFS=. read -r major minor patch <<< "$old"
case "$part" in
  patch) patch=$((patch + 1)) ;;
  minor) minor=$((minor + 1)); patch=0 ;;
  major) major=$((major + 1)); minor=0; patch=0 ;;
esac
new="$major.$minor.$patch"
printf '%s\n' "$new" > VERSION
echo "VERSION $old -> $new"

if [[ -n "$message" ]]; then
  today="$(date +%F)"
  printf '\n## [%s] %s\n\n%s\n' "$new" "$today" "$message" >> CHANGELOG.md
fi

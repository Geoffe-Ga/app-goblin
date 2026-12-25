#!/usr/bin/env bash
# scripts/release.sh - Raise the version everywhere and write the changelog entry
# Usage: ./scripts/release.sh <version> [--help]

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MANIFEST="plugin/.claude-plugin/plugin.json"
PACKAGE="app_goblin/__init__.py"
CHANGELOG="CHANGELOG.md"

refuse() {
    echo "Not released: $1" >&2
    exit 1
}

usage() {
    cat << USAGE
Usage: $(basename "$0") <version>

Raises the version in the package and the plugin together, and writes the
changelog entry from the changes merged since the last release. First it replays
the recorded situations of each skill that changed, and stops if one fails. It
changes three files and commits nothing. See docs/releasing.md for the whole path.

EXAMPLE:
    $(basename "$0") 0.2.0
USAGE
}

# Succeeds when version $1 is higher than version $2. Both must be x.y.z.
is_higher() {
    local new old i
    IFS=. read -r -a new <<< "$1"
    IFS=. read -r -a old <<< "$2"
    for i in 0 1 2; do
        if ((new[i] != old[i])); then
            ((new[i] > old[i]))
            return
        fi
    done
    return 1
}

# Prints one line for each change since commit $1 that people will notice.
list_changes() {
    local subject kind lines=""
    local pattern='^(feat|fix|perf|revert)(\([^)]*\))?!?: (.+)$'
    while IFS= read -r subject; do
        if [[ $subject =~ $pattern ]]; then
            case ${BASH_REMATCH[1]} in
                feat) kind="Added" ;;
                fix) kind="Fixed" ;;
                perf) kind="Faster" ;;
                *) kind="Undone" ;;
            esac
            lines+="- $kind: ${BASH_REMATCH[3]}"$'\n'
        elif [[ $subject == 'Revert "'* ]]; then
            lines+="- Undone: ${subject#Revert }"$'\n'
        fi
    done < <(git log --reverse --format=%s "$1..HEAD" -- plugin app_goblin)
    printf '%s' "${lines:-"- Nothing you'd notice"}"
}

# Replaces a file's text with stdin, and keeps the file's permissions.
rewrite() {
    local text
    text="$(cat)"
    printf '%s\n' "$text" > "$1"
}

if [[ $# -ne 1 ]]; then
    usage >&2
    exit 2
fi
if [[ $1 == --help ]]; then
    usage
    exit 0
fi

NEW="$1"
NUMBER='(0|[1-9][0-9]{0,8})'
[[ $NEW =~ ^$NUMBER\.$NUMBER\.$NUMBER$ ]] ||
    refuse "\"$NEW\" isn't a version. Write three numbers, such as 0.2.0."

cd "$PROJECT_ROOT"

CURRENT="$(sed -n 's/^  "version": "\(.*\)",$/\1/p' "$MANIFEST")"
PACKAGED="$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' "$PACKAGE")"
[[ $CURRENT =~ ^$NUMBER\.$NUMBER\.$NUMBER$ ]] ||
    refuse "$MANIFEST holds no x.y.z version on a line of its own."
[[ $CURRENT == "$PACKAGED" ]] ||
    refuse "the plugin says $CURRENT and the package says \"$PACKAGED\". Make them agree first."
is_higher "$NEW" "$CURRENT" ||
    refuse "$NEW isn't higher than $CURRENT, so nobody would get it."

[[ "$(git rev-parse --is-shallow-repository)" == false ]] ||
    refuse "this clone is missing history. Run: git fetch --unshallow"
[[ -z "$(git status --porcelain -- "$MANIFEST" "$PACKAGE" "$CHANGELOG")" ]] ||
    refuse "the version files or the changelog have changes that aren't committed."

# The last release is the last commit that changed the plugin's version line.
LAST="$(git log -1 --format=%H -G'^  "version":' -- "$MANIFEST")"
CHANGES="$(list_changes "$LAST")"

# A skill that changed has to pass its recorded situations. Nothing is written yet.
python3 scripts/run_situations.py --since "$LAST" ||
    refuse "a skill that changed no longer fits a situation it was recorded in."

sed "s/^  \"version\": \".*\",\$/  \"version\": \"$NEW\",/" "$MANIFEST" | rewrite "$MANIFEST"
sed "s/^__version__ = \".*\"\$/__version__ = \"$NEW\"/" "$PACKAGE" | rewrite "$PACKAGE"
{
    sed '/^## /,$d' "$CHANGELOG"
    printf '## %s (%s)\n\n%s\n\n' "$NEW" "$(date +%F)" "$CHANGES"
    sed -n '/^## /,$p' "$CHANGELOG"
} | rewrite "$CHANGELOG"

echo "Ready: $CURRENT is now $NEW in both files, and $CHANGELOG has its entry."
echo "Read the entry, then open a pull request titled: chore(release): $NEW"

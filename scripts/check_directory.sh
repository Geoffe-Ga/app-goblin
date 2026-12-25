#!/usr/bin/env bash
# scripts/check_directory.sh - List what Claude's directory would still ask for
# Usage: ./scripts/check_directory.sh [--help]

set -euo pipefail

HERE="${BASH_SOURCE[0]}"
[[ $HERE == */* ]] || HERE="./$HERE"
cd "${HERE%/*}/.."

# What the directory asks for and Claude's own check doesn't look for:
# the file, the words for it, and the issue that brings it.
WANTED=(
    "LICENSE|A license file|175"
    "docs/privacy.md|A privacy page|176"
    "docs/support.md|A support contact|177"
    "docs/directory/examples.md|Three example prompts|178"
)
GAPS=()

usage() {
    cat << EOF
Usage: ${BASH_SOURCE[0]##*/}

Runs Claude's own check on the plugin and the marketplace file, in strict mode,
and lists what Claude's directory would still ask for. Run it before a release.
It changes nothing and submits nothing. It needs Claude Code 2.1.305 or newer.
What only the directory itself can check is in docs/directory/checklist.md.

EXIT CODES:
    0           Nothing is missing
    1           Something is missing, and the list says what
    2           It couldn't look
EOF
}

stop() {
    echo "Not checked: $1" >&2
    exit 2
}

# Runs one of Claude's checks with the words after $1. A failure goes on the
# list as something to fix in $1.
check() {
    local where=$1
    shift
    echo "=== Claude's check of $where ==="
    claude plugin validate --strict "$@" ||
        GAPS+=("A fix in $where. Claude's check above says which")
    echo ""
}

if [[ $# -gt 0 ]]; then
    if [[ $1 == --help ]]; then
        usage
        exit 0
    fi
    usage >&2
    exit 2
fi

command -v claude > /dev/null ||
    stop "this needs Claude Code. See https://code.claude.com/docs/en/setup"
[[ "$(claude plugin validate --help)" == *--profile* ]] ||
    stop "this Claude Code is too old to know the directory's rules. Run: claude update"

check "the plugin" --profile directory plugin
check "the marketplace file" .

for entry in "${WANTED[@]}"; do
    IFS='|' read -r file words issue <<< "$entry"
    [[ -s $file ]] || GAPS+=("$words: $file (#$issue)")
done

if [[ ${#GAPS[@]} -eq 0 ]]; then
    echo "Nothing is missing that can be checked here. The rest is in docs/directory/checklist.md."
    exit 0
fi
echo "The directory would still ask for:"
printf -- '- %s\n' "${GAPS[@]}"
exit 1

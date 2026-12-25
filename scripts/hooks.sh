#!/usr/bin/env bash
# scripts/hooks.sh - Run every pre-commit hook, the way CI does
# Usage: ./scripts/hooks.sh [--verbose] [--help]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

VERBOSE=false

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --verbose)
            VERBOSE=true
            shift
            ;;
        --help)
            cat << EOF
Usage: $(basename "$0") [OPTIONS]

Run every pre-commit hook on every file, new ones too.

Some hooks repair a file. That still counts as a failure, as it does in CI:
look at the change, keep it, and run this again.

The first run on a computer downloads each hook, which takes a minute or two.
The hooks need Python 3.11, beside whichever version you work with.

OPTIONS:
    --verbose   Show detailed output
    --help      Display this help message

EXIT CODES:
    0           Every hook passed
    1           A hook found or repaired something
    2           Error running the hooks

EXAMPLES:
    $(basename "$0")          # Run the hooks
    $(basename "$0") --verbose # Show detailed output
EOF
            exit 0
            ;;
        *)
            echo "Error: Unknown option: $1" >&2
            exit 2
            ;;
    esac
done

cd "$PROJECT_ROOT"

# Set verbosity
if $VERBOSE; then
    set -x
fi

echo "=== Pre-commit hooks ==="

if ! command -v pre-commit &> /dev/null; then
    echo "Error: pre-commit isn't installed. Run: pip install -r requirements-dev.txt" >&2
    exit 2
fi

# --all-files would leave out a file that git doesn't know yet, and CI would
# then be the first to check it. The hook that's skipped guards commits to main.
if git ls-files -z --cached --others --exclude-standard |
    SKIP=no-commit-to-branch xargs -0 pre-commit run --show-diff-on-failure --files; then
    echo "✓ Hooks passed"
    exit 0
else
    echo "✗ Hooks failed. If they repaired a file, look at the change and run this again" >&2
    exit 1
fi

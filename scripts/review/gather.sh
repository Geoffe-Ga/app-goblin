#!/usr/bin/env bash
# Find the open pull request for COMMIT and save what the reviewer reads.
# Needs: GH_TOKEN, REPO, COMMIT, BRANCH, RUN_URL, TOKEN_IS_SET, GITHUB_OUTPUT
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

skip() {
    echo "$1"
    echo "ready=false" >> "$GITHUB_OUTPUT"
    exit 0
}

number="$(gh api -X GET "repos/$REPO/pulls" -f state=open -f base=main \
    -f head="${REPO%%/*}:$BRANCH" \
    --jq "[.[] | select(.head.sha == \"$COMMIT\")][0].number // empty")"
[ -n "$number" ] || skip "No open pull request has $COMMIT as its newest commit."

if [ "$TOKEN_IS_SET" != "true" ]; then
    "$here/set_status.sh" pending "Waiting for the reviewer to be connected"
    skip "CLAUDE_CODE_OAUTH_TOKEN isn't saved in this repo yet."
fi

"$here/set_status.sh" pending "Reviewing this commit"
mkdir -p review
gh api "repos/$REPO/pulls/$number" \
    --jq '{number, title, body, additions, deletions, changed_files}' \
    > review/pull_request.json
gh api -H "Accept: application/vnd.github.v3.diff" \
    "repos/$REPO/compare/main...$COMMIT" > review/changes.diff
[ -s review/changes.diff ] || { echo "The change is empty." >&2; exit 1; }
{
    echo "ready=true"
    echo "number=$number"
} >> "$GITHUB_OUTPUT"

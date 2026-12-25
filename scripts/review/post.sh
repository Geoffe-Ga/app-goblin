#!/usr/bin/env bash
# Post the verdict on the pull request and show it on the commit.
# Needs: GH_TOKEN, REPO, COMMIT, RUN_URL, NUMBER, REVIEW
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if ! verdict="$(python3 "$here/verdict.py" \
    --commit "$COMMIT" --run-url "$RUN_URL" --out comment.md)"; then
    "$here/set_status.sh" failure "The review ended without a verdict"
    exit 1
fi

gh api "repos/$REPO/issues/$NUMBER/comments" -F body=@comment.md --silent

case "$verdict" in
    LGTM) "$here/set_status.sh" success "Looks good" ;;
    COMMENTS) "$here/set_status.sh" success "Good, with comments to file" ;;
    *)
        "$here/set_status.sh" failure "Changes requested"
        exit 1
        ;;
esac

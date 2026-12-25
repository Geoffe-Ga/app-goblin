#!/usr/bin/env bash
# Show the review's state on COMMIT: set_status.sh <pending|success|failure> <text>
# Needs: GH_TOKEN, REPO, COMMIT, RUN_URL
set -euo pipefail

gh api "repos/$REPO/statuses/$COMMIT" -f context="Claude review" \
    -f state="$1" -f description="$2" -f target_url="$RUN_URL" --silent

#!/usr/bin/env bash
# Rename agent rules in a checkout, so they can be read but never load by themselves.
set -euo pipefail

root="$1"
find "$root" -depth \( -name .claude -o -name .mcp.json -o -iname 'CLAUDE*.md' -o -iname AGENTS.md \) \
    -not -path "$root/.git/*" \
    -exec sh -c 'for path; do mv "$path" "$path.under-review.txt"; done' sh {} +

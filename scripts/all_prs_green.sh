#!/usr/bin/env bash
# Used by the pr-babysitter verifier. Exit 0 when no open PR needs attention right now.
# Replace the body with your real check (e.g. `gh pr list` + CI status). The default is a
# safe placeholder that reports "nothing actionable" so the poller idles rather than thrashes.
set -euo pipefail

# Example real implementation (requires gh):
#   failing=$(gh pr list --author "@me" --json number,statusCheckRollup \
#     --jq '[.[] | select(any(.statusCheckRollup[]?; .conclusion=="FAILURE"))] | length')
#   [ "$failing" -eq 0 ]
exit 0

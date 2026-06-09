#!/usr/bin/env bash
# Used by the pr-babysitter verifier as a progress signal: print the number of currently
# failing CI checks across your open PRs. The no-progress guardrail watches this shrink.
# Default placeholder prints 0; replace with a real `gh` query.
set -euo pipefail

# Example real implementation (requires gh):
#   gh pr list --author "@me" --json statusCheckRollup \
#     --jq '[.[].statusCheckRollup[]? | select(.conclusion=="FAILURE")] | length'
echo 0

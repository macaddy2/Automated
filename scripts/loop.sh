#!/usr/bin/env bash
# Zero-dependency loop: the smallest possible "design the loop, not the prompt".
#
# Runs `claude -p` repeatedly toward a goal until a verifier command passes, a max-iteration
# count is hit, or a cumulative dollar budget is exhausted. This is the bash analogue of the
# Python `continuous_work` strategy — handy when you want a loop with no Python at all.
#
# Usage:
#   scripts/loop.sh -g "fix the failing tests" -v "make test" [-b 5.00] [-n 20] [-m claude-opus-4-8]
#
# For real loops (multi-agent, pollers, durable git state, no-progress detection, resume),
# use the Python engine:  automated run loops/<name>.yaml
set -euo pipefail

GOAL=""
VERIFY="false"            # command that exits 0 when the goal is met
BUDGET="5.00"             # cumulative USD ceiling
MAX_ITERS=20
MODEL="claude-opus-4-8"
PERMISSION="dontAsk"

while getopts "g:v:b:n:m:p:h" opt; do
  case "$opt" in
    g) GOAL="$OPTARG" ;;
    v) VERIFY="$OPTARG" ;;
    b) BUDGET="$OPTARG" ;;
    n) MAX_ITERS="$OPTARG" ;;
    m) MODEL="$OPTARG" ;;
    p) PERMISSION="$OPTARG" ;;
    h) grep '^#' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "see -h for usage" >&2; exit 2 ;;
  esac
done

[ -z "$GOAL" ] && { echo "error: -g <goal> is required" >&2; exit 2; }
command -v claude >/dev/null || { echo "error: claude CLI not found" >&2; exit 1; }
command -v jq >/dev/null || { echo "error: jq is required to parse cost" >&2; exit 1; }

spent="0"
session=""

for i in $(seq 1 "$MAX_ITERS"); do
  # Verify first: if already done, stop.
  if eval "$VERIFY" >/dev/null 2>&1; then
    echo "[done] verifier passed after $((i-1)) ticks (spent \$$spent)"
    exit 0
  fi

  remaining=$(awk -v b="$BUDGET" -v s="$spent" 'BEGIN{r=b-s; if(r<0)r=0; printf "%.4f", r}')
  if awk -v r="$remaining" 'BEGIN{exit !(r<=0.0001)}'; then
    echo "[stop] budget exhausted (\$$spent of \$$BUDGET)"; exit 1
  fi

  echo "[tick $i] remaining budget \$$remaining"
  resume_args=()
  [ -n "$session" ] && resume_args=(--resume "$session")

  out=$(claude -p "Work toward this goal; make one concrete, verifiable step. GOAL: $GOAL" \
      --output-format json \
      --permission-mode "$PERMISSION" \
      --model "$MODEL" \
      --max-budget-usd "$remaining" \
      "${resume_args[@]}" 2>/dev/null)

  cost=$(echo "$out" | jq -r '.total_cost_usd // 0')
  session=$(echo "$out" | jq -r '.session_id // empty')
  subtype=$(echo "$out" | jq -r '.subtype // "success"')
  spent=$(awk -v s="$spent" -v c="$cost" 'BEGIN{printf "%.4f", s+c}')
  echo "        cost \$$cost  cumulative \$$spent  subtype=$subtype"

  if [ "$subtype" = "error_max_budget_usd" ]; then
    echo "[stop] native budget ceiling reached (\$$spent)"; exit 1
  fi
done

echo "[stop] max iterations ($MAX_ITERS) reached without passing verifier (spent \$$spent)"
exit 1

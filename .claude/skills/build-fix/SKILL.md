---
name: build-fix
description: >-
  Diagnose and fix a failing build or test suite by making the smallest correct change, then
  re-running the relevant checks. Use inside autonomous coding loops whenever tests or the
  build are red and need to be driven back to green.
---

# build-fix

A sharp, reusable unit of work for the autonomous coding loop — the article's point that a
loop is only valuable if it calls *named skills*, not re-derived prompts.

## Procedure
1. Run the failing check and read the actual error (do not guess). Prefer the narrowest command
   that reproduces the failure (a single test) over the whole suite.
2. Form one hypothesis for the root cause. Inspect the implicated code and its callers.
3. Make the smallest change that addresses the root cause — not the symptom. Avoid touching
   unrelated code; never weaken or delete a test to make it pass.
4. Re-run the check. If green, run the broader suite to confirm no regression.
5. Report what changed and why in one line, and set `progress_made` accordingly:
   - real fix landed or failures decreased → `progress_made: true`
   - blocked / no change made → `progress_made: false` with a clear blocker note.

## Guardrails
- Do not commit secrets or disable safety checks to pass.
- If the same failure persists across attempts, say so explicitly rather than thrashing — the
  loop's no-progress detector will halt, which is the correct outcome.

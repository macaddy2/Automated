---
name: research-synthesis
description: >-
  Run a research-to-output pipeline: gather sources, extract claims, verify them, and
  synthesize a cited deliverable. Use inside the research-pipeline loop, one stage per tick.
---

# research-synthesis

A reusable pipeline skill for the research → draft → review → publish loop.

## Stages (advance the earliest unmet one each tick)
1. **Gather** — collect relevant, credible sources for the question; record URLs.
2. **Extract** — pull the key claims/data, each tied to its source.
3. **Verify** — adversarially check the load-bearing claims against independent sources; drop or
   flag anything that does not hold up.
4. **Draft** — synthesize a structured, cited deliverable that directly answers the question.
5. **Review** — check the draft against the rubric (completeness, accuracy, citations, clarity)
   and fix gaps. Persist the final artifact to disk.

## Output contract
- Persist intermediate state to disk so a crash resumes at the right stage.
- State which stage you completed this tick in your note; set `progress_made: true` when a stage
  advances. Never fabricate a source or a citation.

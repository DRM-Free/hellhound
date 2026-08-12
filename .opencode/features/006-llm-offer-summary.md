# Feature #6 — LLM offer summary on the review card

**Status:** in-progress
**Priority:** high
**Area:** web, curator

## Description

Show a short LLM-generated summary of each offer so the role's goal is
immediately visible without reading the full description.

## Evidence (docs/feedback-analysis.md)

- Instacart AI Engagement Manager: "I think an agent should be able to
  summarize offers when necessary to explain the goal of the position so it
  becomes immediately visible whether I am cut for a role or interested in the
  stack."

## Proposed

- Curator (or a reviewer-specific LLM call) produces a 1–2 sentence summary
  per offer; the review card shows it above the description.
- Local LLM only (same stack); degrade gracefully when the LLM is down.

## Progress

- **Done (2026-08-12):** `prompts/offer_summary.md` instruction file;
  `src/summaries.py` generates and caches a quick view (field, required
  skills, activities) in `data/offer_summaries.json`; the review UI shows it
  on the card and adds a Skip button/key (`s`) for fast triage.
- **Done (2026-08-12):** summaries now include an estimated `experience`
  level; `scripts/tools/prewarm_summaries.py` pre-generates summaries in the
  background (resumable/idempotent) so the review UI reads them from cache
  instead of generating on display.

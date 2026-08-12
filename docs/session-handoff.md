# Session Handoff

Dated entries recording running state, what works, dead-ends, and next steps.
Append a new entry when ending a session with work left in progress, and commit
it with that work (see AGENTS.md "Execution Patterns").

## 2026-08-12 — Offer summaries: experience level + background prewarm

**Running state:** Offer summaries now include an estimated experience level,
and are pre-generated in the background (`scripts/tools/prewarm_summaries.py`)
into `data/offer_summaries.json`, so the review UI reads them from cache
instead of generating on display.

**What works:**
- `prompts/offer_summary.md` + `src/summaries.py` produce
  `{field, required_skills, activities, experience}`; UI shows an `exp:` chip.
- Prewarmer is resumable/idempotent (skips cached uids), writes the decision
  ledger for summary generations, and runs headless via nohup.
- Cache was cleared once to regenerate all summaries with the experience
  field; prewarm kicked off in the background.
- 75 unit tests pass.

**Notes:**
- The review server's on-demand `/api/summarize` remains as a fallback for
  offers added between prewarms.

**Open items (also in `.opencode/needs_input.json`):**
- `review-leads-and-tune-prefs`, `enable-systemd-timer`,
  `prioritize-feedback-improvements`.

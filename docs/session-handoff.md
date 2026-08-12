# Session Handoff

Dated entries recording running state, what works, dead-ends, and next steps.
Append a new entry when ending a session with work left in progress, and commit
it with that work (see AGENTS.md "Execution Patterns").

## 2026-08-12 — Expanded fetch pool + excluded-offers LLM audit tool

**Running state:** Pool expanded to ~278 offers (≤30 days): We Work Remotely
general + tech category feeds (deduped union, ~253), Remotive (17), Landing.Jobs
(8 ≤30d — the rest are stale). Age filter default `--max-age-days 30`.

**What works:**
- `src/llm.py` — shared OpenAI-compatible LLM client (env `LLM_API_BASE_URL` /
  `LLM_API_KEY` / `LLM_MODEL`, default `qwen2.5-coder:7b-64k`); curator
  delegates to it.
- `prompts/excluded_offers_review.md` + `scripts/tools/review_excluded.py` —
  audits `keep=False` offers with the local LLM (KEEP/DROP/UNCERTAIN) and
  writes `output/excluded_review.md`. Currently 0 excluded offers, so it exits
  cleanly until the location filter (or a new filter) actually excludes things.
- 51 unit tests pass.

**Notes:**
- Landing.Jobs exposes 50 but only 8 are ≤30 days old — verified real, not a
  parsing bug.
- The excluded-audit tool is the recall guard for the "incomplete pool" concern:
  whatever is dropped before review is still inspectable.

**Open items (also in `.opencode/needs_input.json`):**
- `review-leads-and-tune-prefs`, `enable-systemd-timer`,
  `prioritize-feedback-improvements` (features #5–#8, bugs #1–#2).

**Next steps:**
- Rate the new 278-offer pool in the review UI.
- Decide on feedback improvements (needs-input item).

# Session Handoff

Dated entries recording running state, what works, dead-ends, and next steps.
Append a new entry when ending a session with work left in progress, and commit
it with that work (see AGENTS.md "Execution Patterns").

## 2026-08-12 — Pivot to agent-based relevance filtering

**Running state:** The relevance filter is now agent-driven. The LLM judges
each offer's stack/seniority against the profile, CV, focus, and feedback,
giving a KEEP / MAYBE / DROP verdict per offer. The review site has a filter
level selector: **no filter** (all), **moderate** (hides DROP, default),
**strict** (only KEEP). Deterministic domain hard-exclusion was removed (the
agent judges stack); location exclusions and focus/seniority scoring remain.

**What works:**
- `src/filter_llm.py` + `prompts/offer_filter.md`: KEEP/MAYBE/DROP verdicts
  stored per offer (`llm_verdict`); `ScoredJob.llm_drop` is now derived.
- Review UI: `no filter / moderate / strict` selector (persisted), DROP badge
  "likely irrelevant", MAYBE badge "borderline".
- Verified on the full pool: verdicts DROP 246 / MAYBE 26 / KEEP 5 → levels
  no filter 277, moderate 31, strict 5. SuperPlane Product Engineer → DROP
  ("Not a Machine Learning role").
- 76 unit tests pass.

**Notes:**
- No filter now shows everything (incl. domain mismatches) — by design; the
  agent verdicts carry the filtering at moderate/strict.
- Agent precision is imperfect (strict's KEEP set still has an odd devops
  entry) — the decision ledger tracks it for model comparison.

**Open items (also in `.opencode/needs_input.json`):**
- `review-leads-and-tune-prefs`, `enable-systemd-timer`,
  `prioritize-feedback-improvements`.

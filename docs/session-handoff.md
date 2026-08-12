# Session Handoff

Dated entries recording running state, what works, dead-ends, and next steps.
Append a new entry when ending a session with work left in progress, and commit
it with that work (see AGENTS.md "Execution Patterns").

## 2026-08-12 — Bug #3 fixed: generalist full-stack roles excluded

**Running state:** Relevance filter now excludes generalist full-stack roles
and reads seniority from descriptions.

**What works:**
- `relevance.excluded_domains` gains product engineer, fullstack, full stack,
  frontend; `_seniority_penalty` scans description seniority phrases
  (`seniority_phrases`: mid-level to senior, senior level) and explicit
  "N+ years" requirements.
- Verified: `Product Engineer @ SuperPlane` now `keep=False`; 11
  full-stack/frontend offers excluded (pool 193 → 183).
- 77 unit tests pass.

**Notes:**
- The LLM filter had also missed this offer (advisory KEEP) — recorded in the
  decision ledger; the deterministic rules now carry it.

**Open items (also in `.opencode/needs_input.json`):**
- `review-leads-and-tune-prefs`, `enable-systemd-timer`,
  `prioritize-feedback-improvements`.

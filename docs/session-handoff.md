# Session Handoff

Dated entries recording running state, what works, dead-ends, and next steps.
Append a new entry when ending a session with work left in progress, and commit
it with that work (see AGENTS.md "Execution Patterns").

## 2026-08-12 — Platform strategy note + Feature #3 filed

**Running state:** Unchanged; dev dashboard = willhaben-plus issue_tui.py copy.

**What works:**
- Same as prior entry. Fetcher still pulls We Work Remotely, Remotive,
  Landing.Jobs (166 jobs on the last run).
- 30 unit tests pass.

**Docs added:**
- `docs/platform-strategy.md` — three-phase platform strategy note
  (direct-to-founder hubs, contract networks, remote curators) with per-platform
  usage guidance.
- `.opencode/features/003-more-job-platforms.md` + index row — feature to add
  Wellfound, Gun.io, FreelancerMap, Upwork, Remote OK, JustRemote to the fetcher.

**Next steps:**
- Same as prior entry (start Ollama for LLM enrichment; review leads).
- When implementing Feature #3, verify which platforms expose public RSS/API
  endpoints; some (Wellfound, Upwork) may require auth.

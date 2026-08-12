# Session Handoff

Dated entries recording running state, what works, dead-ends, and next steps.
Append a new entry when ending a session with work left in progress, and commit
it with that work (see AGENTS.md "Execution Patterns").

## 2026-08-12 — Dev dashboard replaced with willhaben-plus issue_tui copy

**Running state:** Dev dashboard is now an exact copy of the willhaben-plus
`issue_tui.py` (`python3 scripts/tools/issue_tui.py`). Dev tasks live in the
`.opencode/` tracker (bugs/, features/, needs_input.json). The markdown dev
log (`logs/dashboard.md` + snapshots) is kept for pipeline status.

**What works:**
- Fetcher pulls We Work Remotely (RSS), Remotive (API), Landing.Jobs (`/api/v1/jobs`).
- Curator scores against `config/user_prefs.json`; degrades to rule-based when
  Ollama is not running (it currently is not).
- CV targeting (feature #1): `src/cv.py` → `output/cv_profile.json`, injected
  into the LLM prompt when Ollama runs.
- Organizer renders prioritized Markdown leads.
- issue_tui.py browses bugs/features/needs-input/feedback (feedback empty until
  a feedback system exists). Needs-input migrated to `.opencode/needs_input.json`
  (willhaben format: flat list, string ids).
- 30 unit tests pass; TUI smoke-tested under a pty (140x40).

**Dead-ends / notes:**
- The bespoke curses dashboard (`scripts/tools/dashboard_tui.py`) was removed;
  the willhaben-plus issue_tui.py is the single dev dashboard now.
- Landing.Jobs' old `/api/v1/posts` endpoint returns 404; the working public
  endpoint is `/api/v1/jobs` (flat JSON array, `locations` are dicts).
- The CV does not state seniority or "N years" signals, so those derive empty.

**Open items (also in `.opencode/needs_input.json`):**
- `review-leads-and-tune-prefs`: review leads, tune `config/user_prefs.json`.
- `enable-systemd-timer`: decide on `systemctl --user enable --now curate-jobs.timer`.

**Next steps:**
- Start Ollama, pull a model, re-run the pipeline for LLM-enriched analyses
  that now include the CV profile.
- Review `output/prioritized_leads.md` for false positives and tune preferences.

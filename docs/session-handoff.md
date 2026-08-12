# Session Handoff

Dated entries recording running state, what works, dead-ends, and next steps.
Append a new entry when ending a session with work left in progress, and commit
it with that work (see AGENTS.md "Execution Patterns").

## 2026-08-12 — CV targeting feature implemented (feature #001)

**Running state:** Pipeline runs end-to-end. CV at `config/cv.pdf` is parsed
into `output/cv_profile.json` (`python3 src/cv.py`); the curator injects the
profile into the LLM prompt when Ollama enrichment is active.

**What works:**
- Fetcher pulls We Work Remotely (RSS), Remotive (API), Landing.Jobs (`/api/v1/jobs`).
- Curator scores against `config/user_prefs.json`; degrades to rule-based when
  Ollama is not running (it currently is not — `ollama serve` + a model are needed
  for LLM enrichment).
- CV extraction via `pdftotext` (poppler) with a stdlib zlib fallback; derived
  profile = skills, role hits, seniority, years, degrees, truncated headline.
- Organizer renders prioritized Markdown leads.
- Dashboard: interactive TUI (`scripts/tools/dashboard_tui.py`) + markdown dev
  log with dated snapshots under `logs/dashboard/`.
- 30 unit tests pass.

**Dead-ends / notes:**
- Landing.Jobs' old `/api/v1/posts` endpoint returns 404; the working public
  endpoint is `/api/v1/jobs` (flat JSON array, `locations` are dicts).
- The CV does not state seniority or "N years" signals, so those derive empty
  until the CV is updated — expected, not a bug.

**Open items (also in `needs_input.json`):**
- #1 Review first prioritized leads; tune `config/user_prefs.json` thresholds/keywords.
- #2 Decide whether to enable `systemctl --user enable --now curate-jobs.timer`.

**Next steps:**
- Start Ollama, pull a model, re-run the pipeline to get LLM-enriched analyses
  that now include the CV profile.
- Review `output/prioritized_leads.md` for false positives and tune preferences.

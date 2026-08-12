# Session Handoff

Dated entries recording running state, what works, dead-ends, and next steps.
Append a new entry when ending a session with work left in progress, and commit
it with that work (see AGENTS.md "Execution Patterns").

## 2026-08-12 — Initial bootstrap

**Running state:** Fresh bootstrap. Pipeline runs end-to-end on Arch:
`./src/run_pipeline.sh` (fetcher -> curator -> organizer -> dashboard).

**What works:**
- Fetcher pulls We Work Remotely (RSS), Remotive (API), Landing.Jobs (`/api/v1/jobs`).
- Curator scores against `config/user_prefs.json`; degrades to rule-based when
  Ollama is not running (it currently is not — `ollama serve` + a model are needed
  for LLM enrichment).
- Organizer renders prioritized Markdown leads.
- Dashboard renders stage heartbeats, platform health, needs-input queue, top leads,
  and changelog into `output/dashboard.md`.
- 18 unit tests pass (`python3 -m unittest discover -s tests -v`).

**Dead-ends / notes:**
- Landing.Jobs' old `/api/v1/posts` endpoint returns 404; the working public
  endpoint is `/api/v1/jobs` (flat JSON array, `locations` are dicts).

**Open items (also in `needs_input.json`):**
- #1 Review first prioritized leads; tune `config/user_prefs.json` thresholds/keywords.
- #2 Decide whether to enable `systemctl --user enable --now curate-jobs.timer`.

**Next steps:**
- Start Ollama, pull a model, re-run the pipeline to get LLM-enriched analyses.
- Review `output/prioritized_leads.md` for false positives and tune preferences.

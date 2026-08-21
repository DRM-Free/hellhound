# Session Handoff

Dated entries recording running state, what works, dead-ends, and next steps.
Append a new entry when ending a session with work left in progress, and commit
it with that work (see AGENTS.md "Execution Patterns").

## 2026-08-21 — Release: renamed to Hellhound, audited, published

- **Renamed** "Job Curator" → **Hellhound** (dashboard title, systemd
  descriptions; `issue_tui.py` vestigial staging path → `hellhound-staging`).
- **Pre-release audit clean**: no secrets or personal data in tree or history
  (CV file never committed; `cv.pdf` in history is only a code path constant).
- **README.md + LICENSE added** (PolyForm Noncommercial 1.0.0, © 2026 Cheffer).
- **Released**: https://github.com/DRM-Free/hellhound (public, master default).
- All 79 tests pass after the rename.

## 2026-08-12 — Session end (full project state)

**What this is:** A job curation pipeline on Arch Linux. Fetch → curate →
organize → dashboard; a web review tool collects human labels that tune the
system; a local LLM (same stack as willhaben-plus) is the relevance judge.

**Run it:**
- Full pipeline: `./src/run_pipeline.sh` (~10 min with LLM on; `--no-llm` for
  rule-only). Individual stages: `python3 src/{fetcher,curator,organizer,dashboard}.py`.
- Review offers: `python3 scripts/tools/review_web.py --open` → http://127.0.0.1:8090/
- Dev dashboard: `python3 scripts/tools/issue_tui.py` (bugs/features/needs-input/feedback).
- Background summary prewarm: `python3 scripts/tools/prewarm_summaries.py`.
- Model comparison: `python3 scripts/tools/compare_models.py [--kind filter --disagree]`.

**LLM stack:** `LLM_API_BASE_URL` (default `http://localhost:11434/v1`),
`LLM_API_KEY`, `LLM_MODEL` (default `qwen2.5-coder:7b-64k`, already in the
local Ollama store — do NOT pull 14b). Ollama is running.

**How filtering works now (the pivot):** The LLM judges each offer's stack and
seniority (KEEP / MAYBE / DROP per offer) using the candidate profile, CV,
mission focus, and prior feedback. The review site exposes a filter level:
**no filter** (all), **moderate** (hides DROP, default), **strict** (only
KEEP). Deterministic domain hard-exclusion was removed; location exclusions
and focus/seniority scoring (config `relevance` + `focus`) remain for ranking.

**What works:**
- Fetcher: WWR general + tech category feeds (deduped), Remotive, Landing.Jobs;
  `--max-age-days` default 30.
- CV targeting: `config/cv.pdf` → `output/cv_profile.json` (`src/cv.py`),
  injected into LLM prompts.
- Decision ledger: `data/llm_decisions.jsonl` records every LLM decision
  (model, timestamp, input_sha) for model comparison; never delete lines.
- Build provenance: fetcher heartbeat records git commit+branch; dashboard
  shows it; review site exposes `GET /api/version` + HTML build comment.
- Agent-done chime: `.opencode/plugins/done-sound.js` plays a chime on
  `session.idle` (needs opencode restart to load).
- 79 unit tests pass (`python3 -m unittest discover -s tests`).

**Dead-ends / notes:**
- qwen 7b is unreliable as a *hard* filter (too lenient or too aggressive
  depending on prompt); it is advisory (levels), and rules carry precision.
- The three current feeds undersupply dedicated vision/medical/agritech roles
  — ranking boosts the few present; real supply needs sourcing (feature #3).
- Wellfound (feature #3) has no public unauthenticated feed — needs probing.
- The review server is currently running on 8090; restart via
  `setsid -f python3 scripts/tools/review_web.py --open >/dev/null 2>&1 </dev/null`.

**Open items (`.opencode/needs_input.json`):**
- `review-leads-and-tune-prefs` — review leads, tune config.
- `enable-systemd-timer` — decide on `systemctl --user enable --now curate-jobs.timer`.
- `prioritize-feedback-improvements` — decide which of features #5–#8 /
  bugs #1–#2 to build first.

**Next steps:**
- Rate offers in the review UI to grow the label set; the levels filter.
- Probe Wellfound for a public endpoint (feature #3) — likely needs auth,
  so it may stay a human-driven source.
- Consider `LLM_MODEL=deepseek-coder-v2:16b-64k` (installed) for a stronger
  filter judge; compare via the ledger.

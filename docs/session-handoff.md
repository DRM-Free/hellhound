# Session Handoff

Dated entries recording running state, what works, dead-ends, and next steps.
Append a new entry when ending a session with work left in progress, and commit
it with that work (see AGENTS.md "Execution Patterns").

## 2026-08-27 — Preference model documented; safe-internet tooling for local agents

- **`config/user_prefs.json` restructured for humans (structure untouched for the app):**
  Added two top-level keys that the pipeline ignores (all consumers read via
  `.get()` with defaults, so nothing breaks):
  - `candidate_profile` — a single plain-language string: French ML engineer in
    Vienna, fluent English / low German, ~3 yoe, 3-month timeline, prefers
    agentic/AI-native environments, plus the three preference tiers verbatim.
  - `tiers` — the three tiers as structured data:
    - `1_top` — computer vision / sensor data / images / deep models used
      directly in industry with real impact; startups and medtech also top tier.
    - `2_second` — any company that embraced the AI trend and is hiring an AI
      engineer, big or small.
    - `3_last` — any job the candidate is qualified for (CS degree or known
      languages, low seniority); plus companies with no open offers that might
      need SW/AI engineers (track, don't score).
  - All existing keys (`target_roles`, `skills`, `locations`, `relevance`,
    `focus`, `scoring`, `thresholds`) kept byte-for-byte so deterministic
    scoring and the LLM filter behave identically. The file was already slim
    (v0.5.0); the "mess" was the absence of a plain-language profile.
  - Verified: valid JSON, app-compatible, 79 tests pass; a vision/medtech
    Vienna job scores 100 (high) vs 20 (low) for a generic backend remote job.
  - `config/user_prefs.example.json` (tracked) mirrors the new keys with
    placeholder text so the repo stays consistent; the real file stays
    gitignored/private.
- **Safe internet for local agents (feature #9, commit `09afa25`):** DDG search
  bridge `scripts/tools/agent_search.py` (mock-by-default, `--live` gated),
  `safe_install.py`, `audit_packages.py`, `opencode.json` permissions (deny
  curl/wget/ssh/pip install/webfetch), model `ollama/qwen3-coder:30b-vram`
  (VRAM-capped 33/49 layers, 10.85 GB, game-safe). Research on running the
  DeepSeek harness with a local model: `~/workspace/coders/DSH_LOCAL_MODEL_NOTES.md`
  (not tried yet; harness web_search does not serve local models).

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
- Agent-done chime: **DISABLED 2026-08-28** — plugin renamed to
  `.opencode/plugins/done-sound.js.disabled` (played `scripts/assets/done-chime.wav`
  on `session.idle`). Re-enable: rename back to `done-sound.js` + restart opencode.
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

## 2026-08-27 (evening) — Agent experiment lessons + nightly setup

**Experiment result (day-long agent on staging, 15 cycles, ~2.5h live):**
- The restart-cycle driver works: long productive cycles (up to 57 min),
  checkpoint.md handoff across fresh contexts, hourly commits.
- **Model choice with game running:** `ollama/qwen3-coder:30b-agent`
  (num_gpu=20, ctx=49152, ~38 tok/s) — game+Steam measured at ~5.5 GB VRAM
  (gamescope upscales to 4K!), so the old 33-layer config left only ~0.5 GB.
  Agent config leaves ~4.3 GB free. Daily variant measured: 2,372 MiB free
  with game on.
- **Nightly variant:** `ollama/qwen3-coder:30b-nightly` (num_gpu=45,
  ctx=32768, ~13.3 GB). Fits only with game off (~14.9 GB free). NOT yet
  load-tested end-to-end — verify at first launch.
- **THE lesson:** the agent hallucinates URLs even when explicitly told not
  to (fabricated `Vienna-X-Meetup` Meetup links, guessed company domains).
  Fix is STRUCTURAL, not behavioral: `scripts/agent/audit_links.py` runs on
  the driver side after every cycle and strips deliverable lines whose URLs
  are dead/unverifiable (soft-404 aware). First run stripped 39 dead links.
  Agent-side evidence-discipline rule (mission rule #3) remains as a
  complement, but never rely on it alone.

**Nightly launch (user will say when):**
```bash
cd /home/cheffer/workspace/job_curator-staging
bash scripts/agent/start_nightly.sh          # 8h, high-VRAM model
# verify model loads first: ollama list | grep nightly
# if OOM (game still running): MODEL=ollama/qwen3-coder:30b-agent bash scripts/agent/start_nightly.sh
```

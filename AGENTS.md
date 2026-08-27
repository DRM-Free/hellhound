# AGENTS.md

Agent behaviors, coding rules, execution patterns, and architectural constraints for this repository. This file contains **no** personal preferences, keywords, or private data and is safe to share on GitHub.

## Project & Release State

- **Project**: **Hellhound** — a job-offer curation pipeline (fetch → curate →
  organize → dashboard). Previously "Job Curator"; renamed 2026-08-21.
- **Released publicly** at https://github.com/DRM-Free/hellhound (PolyForm
  Noncommercial license; master is the default branch; push with
  `git push origin master`).
- **Privacy by design (enforced):** `config/user_prefs.json` and
  `config/cv.pdf` are gitignored and must never be committed, logged, or
  printed (see "Architectural Constraints").
- **Loose ends for future sessions:** see `docs/session-handoff.md` dated
  entries; no blockers at release time.

## Meta-Rule: Keep This File Current

This file is the working contract between the agent and the user. When the codebase, tooling, workflows, or conventions change, update this file in the same change. The user relies on it to understand the project and to hold agents accountable. A stale AGENTS.md is worse than none.

## Architectural Constraints

- Strict separation of concerns across four pipeline stages:
  1. `src/fetcher.py` — pulls raw listings from public RSS/API endpoints of approved platforms.
  2. `src/curator.py` — analyzes, scores, and filters raw listings against user preferences.
  3. `src/organizer.py` — renders curated results into human-readable Markdown leads.
  4. `src/dashboard.py` — renders pipeline health/status into a Markdown dashboard dev log.
- Data flows between stages only through JSON artifacts written to `output/`:
  - `output/raw_jobs.json` (fetcher -> curator)
  - `output/scored_jobs.json` (curator -> organizer)
  - `output/prioritized_leads.md` (organizer, terminal lead artifact)
  - `output/pipeline_state.json` (stage heartbeats, written via `src/status.py`)
  - `logs/dashboard.md` (dashboard, terminal status artifact) + dated snapshots under `logs/dashboard/`
- All user preferences are read exclusively from `config/user_prefs.json`. Never hardcode preference data (roles, skills, locations, scoring) in code, prompts, or this file. Keep that file short and human-editable: one clear place per concern, no redundant keyword lists.
- `config/user_prefs.json` is private and gitignored; never stage, commit, log, or print its contents. A sanitized template lives at `config/user_prefs.example.json` (tracked).
- Modules are self-contained and importable. Stage modules must not import each other; shared schema types live in `src/schema.py`, shared status/logging helpers live in `src/status.py`, the shared LLM client lives in `src/llm.py`, and the CV profile helper lives in `src/cv.py`. LLM instruction templates live in `prompts/` (user preferences are injected at runtime, never hardcoded there).
- `config/cv.pdf` is private and gitignored like `config/user_prefs.json`; never stage, commit, or print its contents. CV processing (`src/cv.py`) extracts text via the `pdftotext` binary (poppler) with a stdlib fallback, derives only a targeting profile (skills, role hits, seniority, years), and writes it to the transient `output/cv_profile.json`. Raw CV text is never persisted or printed.

## Dashboard & Project Status

The dashboard is the primary way the user follows the project. There are two
views: an interactive TUI and a persisted Markdown dev log. Keep both truthful
and up to date.

- The dev dashboard is an **exact copy of the willhaben-plus issue_tui.py** so
  the tool stays familiar across projects: `python3 scripts/tools/issue_tui.py`.
  It browses bugs, feature requests, needs-input items, and feedback.
  Keys: `j/k` or `↑/↓` navigate, `Enter` detail, `/` search, `b` bugs,
  `f` features, `i` needs-input, `p` feedback, `a` toggle all/open, `u` refresh,
  `q` quit. Run with `--all`, `--bugs`, or `--feats`.
- Development tasks are tracked in `.opencode/` (willhaben-plus layout):
  - `.opencode/bugs/` — numbered bug files + `.index.md` (table: `# | Title | Short Title | Severity | Status | Fix Commit | File`)
  - `.opencode/features/` — numbered feature files + `.index.md` (table: `# | Title | Short Title | Status | Priority | Area`)
  - `.opencode/needs_input.json` — flat list of human-actionable items (`id`, `title`, `priority`, `blocking`, `actionable`, `notes`, `done`)
  - To file a task: append a row to the matching `.index.md` **and** create the
    numbered detail file (e.g. `.opencode/features/003-foo.md`), then reference
    the number in commit bodies. Never edit the TUI to display new panels.
- The Markdown dev log is generated each run by `src/dashboard.py` into
  `logs/dashboard.md` with dated snapshots under `logs/dashboard/`, so status
  history accumulates across runs (daily systemd timer produces these too).
- Every stage records a heartbeat through `src/status.record_stage()`. Never
  fake, omit, or rewrite another stage's heartbeat, and never record a status
  that was not actually achieved.
- `.opencode/needs_input.json` is the human-task queue; the TUI shows it as a
  "Needs Input" panel. Add an actionable item (with `done: false`) whenever a
  decision requires the user. Mark items `done: true` (via
  `python3 src/dashboard.py --done <id>`) only once the user has resolved
  them. Never delete items.
- Review feedback (feature #4): `python3 scripts/tools/review_web.py` serves a
  web UI (`web/review.html`) to rate offers Yes/Maybe/No with an optional
  comment. Labels are stored by `src/feedback.py` to `data/feedback_fallback.json`
  (atomic, upsert by uid) — the same file the TUI Feedback panel reads. The
  collected labels will tune curation rules later; never commit `data/`.
- `VERSION` and `CHANGELOG.md` are updated only when a version is shipped (see
  Commit & Version Conventions); the dashboard shows the build commit too.
- Logs accumulate in `logs/<stage>.log` (gitignored). Long-running stages are
  quiet by default: console level is WARNING unless `--verbose` is passed.

## Coding Rules

- Python 3.10+ only; use the standard library. No third-party dependencies in `src/`.
- Every public function gets a docstring; one concern per module.
- Prefer explicit, named arguments over positional magic. Use `argparse` for CLI entry points.
- Handle upstream failures gracefully: a broken platform endpoint must not crash the pipeline (per-platform try/except, partial success allowed). Return empty results, never crash, and report the failure through the heartbeat.
- Fix classes, not instances: never ship a hardcoded value or a narrow branch that only works for one listing, one platform, or one data shape. Model rules as data in `config/` and keep Python a generic engine.
- Build test infrastructure before fixing: reproduce a bug, run the test suite, verify the fix, and re-run the full suite before committing.
- Log errors with `logger.error()`, not `print()`. Let exceptions propagate to a top-level handler that logs the traceback once.
- Never log or print secrets, tokens, or API keys.
- Keep prompts to the local LLM free of hardcoded user preferences; preferences are injected from `config/user_prefs.json` at runtime.

## Agent Behaviors & Communication

- Answer the user's question directly and first; do not jump into implementation before the question is resolved.
- Flag problems, don't silently pivot: if an approach, metric, or external dependency is failing, say so and propose options rather than quietly switching to something unrelated.
- Discuss architectural decisions before implementing them. Get explicit approval before changing inputs or assumptions the user defined.
- Save before you run; commit before closing the session. Never leave uncommitted work that could be lost to a later `git checkout` or a crashed session. An imperfect committed change beats a perfect lost one. Never run a workflow that exists only as an uncommitted temp file.
- File before implement: for non-trivial work, record the intent first (a row
  + detail file in `.opencode/features/` or `.opencode/bugs/`, a
  `CHANGELOG.md` entry, or a `.opencode/needs_input.json` item) before writing
  code, so the work is traceable and the dashboard stays honest.
- Revert failed approaches immediately and document what was tried and why it failed; do not let dead-ends accumulate silently.
- Keep messages brief and direct; this is CLI interaction, not a chat app.

## Safe Internet Access for Local Agents (feature #9, never skip)

Local agents (opencode on `ollama/qwen3-coder:30b-vram`) may need the web for
research, but they must **never** be able to compromise the host machine. The
pattern is ported from the fleahound project and is STRUCTURAL, not
behavioral — an agent that "just tests" something cannot go live by accident.

- **The only sanctioned internet path is the DDG search bridge:**
  `python3 scripts/tools/agent_search.py -m "query" --live` (JSON output,
  `--max-results` cap, politeness delay). **Mock-by-default:** without
  `--live`, NO network call happens. Never use raw `curl`/`wget`/`requests`
  for research; opencode.json denies `curl*`/`wget*`/`nc*`/`ssh*` and
  `webfetch`.
- **Package installs go through `safe_install.py` ONLY:**
  `python3 scripts/tools/safe_install.py <pkg>` (or `-r requirements.txt`).
  It isolates installs (Docker → pip `--dry-run` + `--require-hashes` →
  ephemeral venv) so a hallucinated/malicious package can never touch the
  system Python or leak credentials. Direct `pip install` is denied in
  opencode.json.
- **Every package is verified three ways (`audit_packages.py`):** PyPI
  existence (`check`), project allowlist (`allowlist-check`, list in
  `data/allowed_packages.txt`), and hash pinning (`freeze` →
  `requirements-hashes.txt`). Never install a package that fails `check` or
  `allowlist-check`.
- **Never exfiltrate:** no secrets, tokens, `config/user_prefs.json`,
  `config/cv.pdf`, or cookie files ever leave the machine via search
  queries, commits, or logs. DDG queries are public — never put private data
  in a query.
- **Irreversible actions need human approval:** spending money/credits,
  deleting data, force-pushing, `rm -rf` — state WHAT, WHY, and the impact,
  then wait. If a task could hit one, stop and ask instead of proceeding.
- **Reachability:** the search bridge runs from `.venv/bin/python` (venv has
  `ddgs` + `rich`). If `ddgs` is missing, create the venv with
  `python3 -m venv .venv && .venv/bin/pip install ddgs rich`.

## Commit & Version Conventions

- Use thematic commits grouped by concern, with conventional-commit prefixes: `feat:`, `fix:`, `docs:`, `chore:`, `refactor:`, `test:`, `perf:`, `security:`, `data:`. One concern per commit; never mix unrelated changes in a single commit.
- Version bumps follow **Semantic Versioning and happen only when shipping a meaningful user-facing change — never on every commit**:
  - `fix:` (and user-facing `perf:`/`security:`) → patch (0.x.z)
  - `feat:` → minor (0.x.y)
  - breaking changes (`feat!:` / `BREAKING CHANGE:`) → major (x.y.z)
  - `docs:`, `test:`, `refactor:`, and `chore:` commits skip the bump unless they change user-facing behavior.
  Bump via `bash scripts/bump-version.sh patch|minor|major "<changelog message>"` and stage `VERSION` + `CHANGELOG.md` in the same commit. Each version stays traceable to the commit that shipped it.
- Reference tracked work by id (e.g., `.opencode/needs_input.json` item ids or `.opencode/features/` numbers) in the message body when relevant. Keep the `.opencode/` trackers (bugs, features, needs-input) consistent with every change.
- Build provenance replaces manual counters: the fetcher heartbeat records the git short commit + branch, the dashboard shows it (`Version: v0.x.y (commit a1b2c3d@main)`), and the review site exposes it via `GET /api/version` plus an HTML comment (`<!-- build: ... -->`).
- Before committing: run `git status`, `git diff`, and `git log --oneline -10`; stage only intended files; verify no secrets or private config are staged. Never create throwaway messages like "temp" or "fix previous edit" — a "fix previous edit" is a sign to verify before committing next time.
- Commit at session boundaries: a final thematic commit plus a dated handoff note so the next session starts from a clean, known state.
- Never commit `output/` or `logs/` artifacts; they are transient and gitignored.

## Execution Patterns

- Run the full pipeline on Arch Linux via: `./src/run_pipeline.sh` (fetcher -> curator -> organizer -> dashboard).
- Individual stages: `python3 src/fetcher.py`, `python3 src/curator.py`, `python3 src/organizer.py`, `python3 src/dashboard.py`. Pass `--verbose` for detailed logging; use `--no-llm` to skip LLM enrichment.
- The fetcher pulls We Work Remotely (general + tech category feeds, deduped),
  Remotive, and Landing.Jobs, keeping offers at most `--max-age-days` old
  (default 30; `0` keeps all) to avoid a month-old cap on the general feed.
- Excluded-offer recall audit: `python3 scripts/tools/review_excluded.py` asks
  the local LLM (instruction file `prompts/excluded_offers_review.md`) whether
  any offer excluded before review was actually relevant; report goes to
  `output/excluded_review.md`.
- Model provenance: every LLM decision (filter verdict, score enrichment,
  offer summary) is appended to `data/llm_decisions.jsonl` (gitignored) with
  model, timestamp, and an `input_sha` per offer. Compare models on historical
  tasks with `python3 scripts/tools/compare_models.py` (`--kind filter`,
  `--uid <uid>`, `--disagree`). Never delete or rewrite ledger lines.
- Interactive status: `python3 scripts/tools/issue_tui.py` (dev dashboard — bugs, features, needs-input, feedback).
- Review offers: `python3 scripts/tools/review_web.py` (web UI at `http://127.0.0.1:8090/`; `--open` opens the browser). The card shows a cached local-LLM quick view (field, required skills, activities, estimated experience — `src/summaries.py`, `prompts/offer_summary.md`) plus a Skip button/key; summaries are cached in `data/offer_summaries.json` and pre-generated in the background with `python3 scripts/tools/prewarm_summaries.py` (resumable/idempotent), so the UI never waits on the LLM.
- Relevance filtering is agent-based: the local LLM judges each offer's stack
  and seniority against the candidate profile, CV, mission focus, and prior
  feedback (`src/filter_llm.py`, `prompts/offer_filter.md`), producing a
  KEEP / MAYBE / DROP verdict stored on each offer. The review site exposes a
  filtering level — **no filter** (everything), **moderate** (hides DROP,
  default), **strict** (only KEEP) — instead of a hide-flagged toggle. Rank
  still uses the deterministic `focus`/`seniority` scoring from
  `config/user_prefs.json`; location exclusions stay deterministic.
- Agent-done chime: **DISABLED 2026-08-28** (user request — the chime was
  confusing while other agents ran overnight). The plugin
  `.opencode/plugins/done-sound.js` (played `scripts/assets/done-chime.wav`,
  ~70 KB, on `session.idle`) was renamed to `done-sound.js.disabled`.
  Re-enable by renaming it back to `done-sound.js` + restarting opencode.
- `src/curator.py` enriches scoring through a local, OpenAI-compatible LLM
  (same stack and model as willhaben-plus): `LLM_API_BASE_URL`
  (default `http://localhost:11434/v1`, Ollama or llama.cpp),
  `LLM_API_KEY` (default `any-string`), `LLM_MODEL` (default
  `qwen2.5-coder:7b-64k`, the qwen2.5-coder model already in the local Ollama
  store). If the LLM is unavailable, the curator degrades to deterministic
  rule-based scoring and never fails the pipeline. When it runs, the curator
  loads `output/cv_profile.json` (via `src/cv.py`) and injects it into the
  LLM prompt for better targeting.
- CV profile regeneration (standalone): `python3 src/cv.py`.
- Tests: `python3 -m unittest discover -s tests -v`. Run them before every commit.
- Optional automation: systemd user units `systemd/curate-jobs.service` + `systemd/curate-jobs.timer` run the pipeline daily. Enable with `systemctl --user enable --now curate-jobs.timer`; logs go to `logs/` and the dashboard reflects each run.
- Version bump helper: `bash scripts/bump-version.sh patch|minor|major "<message>"`.
- Session handoff: when ending a session with work left in progress, append a dated entry to `docs/session-handoff.md` (running state, what works, dead-ends, next steps) and commit it with the work.

## Known Stale / Missing

Keep this section honest and current.

- No CI/CD, lint, or typecheck configuration yet (stdlib-only project by design).
- No automated feedback-driven rule tuning yet; the review web tool (feature #4)
  collects labels into `data/feedback_fallback.json` and the first batch is
  analyzed in `docs/feedback-analysis.md` (improvements filed as features
  #5–#8, bugs #1–#2), but the tuning step is not built.
- The dev dashboard (issue_tui.py) requires `rich` (a scripts/tools dependency,
  not part of `src/`); install it with `python3 -m pip install rich`.

# Hellhound — Job Offer Curator

*Named for the watchdog of the underworld: it guards the gate between
"found a job posting" and "worth applying".*

A personal job-search curation pipeline. Every day it fetches job listings
from public RSS/API feeds, scores and filters them against your profile and
preferences, and produces a prioritized Markdown list of leads — plus a
dashboard showing pipeline health.

## Pipeline

Four stages, strictly separated, communicating only through JSON artifacts
in `output/`:

```
fetcher.py    → output/raw_jobs.json        (public RSS/API feeds, no auth)
curator.py    → output/scored_jobs.json     (score/filter vs user_prefs + LLM)
organizer.py  → output/prioritized_leads.md (human-readable leads)
dashboard.py  → logs/dashboard.md           (pipeline health dev log)
```

- **Fetcher** — pulls listings from approved public feeds (We Work Remotely,
  Remotive, landing.jobs) with no authentication; a broken endpoint never
  crashes the stage.
- **Curator** — scores listings against `config/user_prefs.json` (roles,
  skills, locations, seniority, focus domains), with optional LLM-based
  filtering and summaries.
- **Organizer** — renders the scored leads into prioritized Markdown.
- **Dashboard** — per-stage heartbeats and status in a Markdown dev log.

## Installation

```bash
git clone https://github.com/DRM-Free/hellhound.git
cd hellhound
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt   # (if a requirements file is added; see src/)
```

Prerequisites:

- **Python ≥ 3.11**
- **`pdftotext`** (poppler) for CV profile extraction — optional, stdlib
  fallback exists
- **LLM features** (optional): any OpenAI-compatible endpoint
  (`LLM_API_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` env vars; defaults target
  a local llama.cpp/Ollama)

## Configuration (private — never committed)

- `config/user_prefs.json` — your roles, skills, locations, scoring weights.
  A sanitized template lives at `config/user_prefs.example.json`.
- `config/cv.pdf` — your CV; processed locally into a targeting profile
  (`output/cv_profile.json`). Raw CV text is never persisted or printed.
- Both files are gitignored. Never commit them — the repo is meant to stay
  free of your personal data.

## Usage

```bash
# Run the full pipeline once
src/run_pipeline.sh

# Individual stages
python -m src.fetcher      # fetch → output/raw_jobs.json
python -m src.curator      # score/filter → output/scored_jobs.json
python -m src.organizer    # leads → output/prioritized_leads.md
python -m src.dashboard    # status → logs/dashboard.md

# Tests
python -m pytest tests/
```

Optional systemd timer (daily run):

```bash
cp systemd/curate-jobs.service systemd/curate-jobs.timer ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now curate-jobs.timer
```

## Fair-use note

The fetcher reads public, unauthenticated RSS/API endpoints. Those feeds are
third-party services that can change or restrict access at any time — treat
the fetcher as a moving target, respect each platform's terms, and don't
hammer endpoints (the pipeline runs daily, not continuously).

## Development

- Bug reports and feature requests live in `.opencode/bugs/` and
  `.opencode/features/` (numbered markdown + index).
- Versioning: SemVer in `VERSION`, bumped via `scripts/bump-version.sh`.
- Sessions resume from `docs/session-handoff.md`.

## License

[PolyForm Noncommercial License 1.0.0](LICENSE) — Copyright (c) 2026 Cheffer.

**Non-commercial use only.** Private, personal, hobby, educational, and
research use is permitted. Any use intended for commercial advantage or
monetary compensation is **not** permitted and remains reserved to the author
as of 2026-08-21. Provided "as is", without warranty of any kind.

# Session Handoff

Dated entries recording running state, what works, dead-ends, and next steps.
Append a new entry when ending a session with work left in progress, and commit
it with that work (see AGENTS.md "Execution Patterns").

## 2026-08-12 — Web review tool shipped (feature #4, collecting labels)

**Running state:** Curator uses the willhaben-plus LLM stack
(`LLM_MODEL` default `qwen2.5-coder:7b-64k`, the installed model). Review UI
live: `python3 scripts/tools/review_web.py` → http://127.0.0.1:8090/.

**What works:**
- `scripts/tools/review_web.py` (stdlib http.server) serves `web/review.html`;
  offers presented one at a time with Yes/Maybe/No + optional comment.
  Keyboard: `y`/`m`/`n` rate, `c` comment, `j`/`k` skip, Enter submits.
  Descriptions are HTML-stripped at ingestion (`src/fetcher.py:html_to_text`)
  with a client-side fallback sanitizer in the UI.
- `src/feedback.py` stores labels to `data/feedback_fallback.json` (atomic
  writes, upsert by uid, keeps score_at_review) — same file the issue_tui.py
  Feedback panel reads, so ratings show in the dev dashboard.
- 43 unit tests pass, incl. an HTTP round-trip through the real server.

**Notes:**
- `data/` is gitignored — labels are collected locally, not committed.
- Ratings upsert by offer uid; re-rating updates the same row.

**Open items (also in `.opencode/needs_input.json`):**
- `review-leads-and-tune-prefs`: review leads, tune `config/user_prefs.json`.
- `enable-systemd-timer`: decide on `systemctl --user enable --now curate-jobs.timer`.

**Next steps:**
- Rate offers in the review UI to grow the label set.
- Build the rule-tuning step (feature #4 remaining): suggest `config/user_prefs.json`
  changes from labels and measure precision/recall.

# Session Handoff

Dated entries recording running state, what works, dead-ends, and next steps.
Append a new entry when ending a session with work left in progress, and commit
it with that work (see AGENTS.md "Execution Patterns").

## 2026-08-12 — Agent-done chime + LLM offer summaries

**Running state:** Review tool now shows a local-LLM quick view per offer
(field, required skills, activities) and a Skip button/key. An opencode plugin
plays a chime when the agent finishes a turn.

**What works:**
- `.opencode/plugins/done-sound.js` plays `scripts/assets/done-chime.wav` on
  `session.idle` via pw-play/paplay/aplay/mpv; startup/duplicate bursts
  suppressed.
- `src/summaries.py` + `prompts/offer_summary.md`: on-demand LLM summary,
  cached in `data/offer_summaries.json`; `POST /api/summarize` in
  `review_web.py`. Verified live with Ollama: fintech summary in ~2s.
- Ollama is running; `available()` resolves to the configured
  `qwen2.5-coder:7b-64k`.
- 54 unit tests pass.

**Notes:**
- The user's `review_web.py --open` server was restarted after testing.
- The sound plugin needs an opencode restart to take effect (config loaded at
  startup).

**Open items (also in `.opencode/needs_input.json`):**
- `review-leads-and-tune-prefs`, `enable-systemd-timer`,
  `prioritize-feedback-improvements` (features #5–#8, bugs #1–#2).

**Next steps:**
- Restart opencode so the chime plugin loads; rate the expanded 278-offer pool.

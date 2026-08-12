# Session Handoff

Dated entries recording running state, what works, dead-ends, and next steps.
Append a new entry when ending a session with work left in progress, and commit
it with that work (see AGENTS.md "Execution Patterns").

## 2026-08-12 — Config slimmed; feature #4 filed (human-in-the-loop review)

**Running state:** Unchanged; dev dashboard = willhaben-plus issue_tui.py copy.

**What works:**
- Same as prior entries. Fetcher pulls We Work Remotely, Remotive, Landing.Jobs.
- 30 unit tests pass; pipeline re-ran with the slim config.

**Config changes (`config/user_prefs.json`):**
- Slimmed to one clear place per concern: `target_roles`, `skills`,
  `locations`, `scoring`, `thresholds`. Removed the redundant keyword lists
  (`role_keywords`, `skill_keywords`, `keywords`) and the inert anti-goal block.
- Data check drove it: **0 of 166 fetched offers** mention leetcode, whiteboard,
  take-home, hackerrank, codility, or coding challenge — the penalty keywords
  never matched real data.
- `scoring` now sums to 100 (role 30, skill 40, location 30). Role matching is
  title-only and never a hard filter, to avoid early false negatives.

**Docs added:**
- `.opencode/features/004-web-review-feedback-loop.md` — web tool to review
  offers with short feedback so curation rules are tuned from real labels;
  captures the future direction of a small local LM for offer filtering and
  query-keyword expansion.

**Known limitation:**
- Substring skill matching produces false positives (e.g., a graphic-designer
  job matching "Machine Learning"/"Python" from description text). The feedback
  loop (feature #4) is the planned fix via human labels.

**Open items (also in `.opencode/needs_input.json`):**
- `review-leads-and-tune-prefs`: review leads, tune `config/user_prefs.json`.
- `enable-systemd-timer`: decide on `systemctl --user enable --now curate-jobs.timer`.

**Next steps:**
- Start Ollama, pull a model, re-run the pipeline for LLM-enriched analyses
  that now include the CV profile.
- Review `output/prioritized_leads.md` for false positives and tune preferences.

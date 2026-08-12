# Session Handoff

Dated entries recording running state, what works, dead-ends, and next steps.
Append a new entry when ending a session with work left in progress, and commit
it with that work (see AGENTS.md "Execution Patterns").

## 2026-08-12 — Mission focus preferences tracked and used for ranking

**Running state:** `config/user_prefs.json` gains a `focus` block: vision-first
ranking (vision/sensor terms boosted on the title), preferred impact domains
(medical, agriculture, preventive maintenance, robotics, engineering),
deferred domains (pure-LLM, cloud pipelines, finance, advertising, CX, backend),
with data-driven term lists and weights.

**What works:**
- `src/curator.py:_focus_score` applies the focus bonus/penalty (word-boundary
  matching, capped at ±50). Vision/LLM strong signals are judged on the title
  to avoid the "description lists many subfields" false positive.
- The focus preferences are also injected into the LLM enrichment prompt
  (`build_prompt`) and the LLM filter context, so the model ranks/flags with
  the same mission in mind.
- VLM/multimodal roles are exempt from the pure-LLM penalty (the compromise).
- 74 unit tests pass.

**Honest finding:** the current three feeds (WWR/Remotive/Landing.Jobs) contain
few dedicated vision/sensor/medical/agritech roles — the ranking boosts the
ones present, but real supply needs targeted sourcing (feature #3, Wellfound
for MedTech/HealthTech/AI startups). Noted in feature #3.

**Open items (also in `.opencode/needs_input.json`):**
- `review-leads-and-tune-prefs`, `enable-systemd-timer`,
  `prioritize-feedback-improvements`.

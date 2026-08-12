# Session Handoff

Dated entries recording running state, what works, dead-ends, and next steps.
Append a new entry when ending a session with work left in progress, and commit
it with that work (see AGENTS.md "Execution Patterns").

## 2026-08-12 — Feedback-driven relevance filtering (rules + advisory LLM)

**Running state:** The reviewer now shows only rule-relevant offers by default
(193 of 278 kept; 177 of those flagged as "likely irrelevant" by the LLM and
hidden behind a toggle). Deterministic rules handle what rules can; the LLM
flags the rest using the candidate's feedback.

**What works:**
- `config/user_prefs.json` `relevance` block: `excluded_domains` (hard drop:
  devops, security, design, sales, support, finance, ...), `seniority_markers`
  + penalty (rank lower, never drop), `locations.description_exclusions`
  (drops "remote from Spain" phrased in descriptions).
- `src/filter_llm.py` + `prompts/offer_filter.md`: LLM classifies offers using
  CV profile + prefs + ALL prior feedback; verdict is **advisory** (badge +
  default-hidden in the UI) — not hard-drop — because evaluation against the
  user's labels showed the 7b model wrongly drops "maybe" offers.
- Evaluation: 16/20 agreement with the user's labels; 9/9 on rejections.
- 63 unit tests pass.

**Notes:**
- The 7b model is unreliable at extremes (dropped 266/277 with a DROP-biased
  prompt; kept obvious junk with a lenient one). Rules carry the precision;
  the LLM flag is a decluttering hint.
- Excluded offers remain in scored_jobs.json; the excluded-audit tool
  (`review_excluded.py`) can inspect them.

**Open items (also in `.opencode/needs_input.json`):**
- `review-leads-and-tune-prefs`, `enable-systemd-timer`,
  `prioritize-feedback-improvements`.

**Next steps:**
- Review the 16 default offers; toggle "hide flagged" to audit what the LLM
  flagged; tune `relevance` lists as feedback grows.
- Consider `LLM_MODEL=deepseek-coder-v2:16b-64k` (installed) if a stronger
  filter judge is wanted.

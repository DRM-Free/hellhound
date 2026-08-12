# Session Handoff

Dated entries recording running state, what works, dead-ends, and next steps.
Append a new entry when ending a session with work left in progress, and commit
it with that work (see AGENTS.md "Execution Patterns").

## 2026-08-12 — LLM decision ledger for model comparison

**Running state:** Every LLM decision is now recorded with model provenance.
`data/llm_decisions.jsonl` (append-only, gitignored) holds filter verdicts,
score enrichment, and offer summaries with model + timestamp + input_sha per
offer. `scripts/tools/compare_models.py` inspects it.

**What works:**
- `src/decisionlog.py`: append/read, per-offer lookups, per-model grouping,
  and disagreement detection (same task + input_sha, different verdicts).
- Curator logs filter + enrichment decisions; summaries log on generation.
- Seeded with the latest run: 193 filter + 193 enrichment decisions under
  `qwen2.5-coder:7b-64k`.
- 69 unit tests pass.

**Notes:**
- To compare a second model, switch `LLM_MODEL` (e.g.
  `deepseek-coder-v2:16b-64k`, installed) on a later run — the same
  `input_sha` tasks will then appear under both models and `--disagree`
  surfaces the differences.

**Open items (also in `.opencode/needs_input.json`):**
- `review-leads-and-tune-prefs`, `enable-systemd-timer`,
  `prioritize-feedback-improvements`.

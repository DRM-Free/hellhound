# Session Handoff

Dated entries recording running state, what works, dead-ends, and next steps.
Append a new entry when ending a session with work left in progress, and commit
it with that work (see AGENTS.md "Execution Patterns").

## 2026-08-12 — Curator uses the willhaben-plus LLM stack (qwen2.5-coder-14b)

**Running state:** Curator now talks to an OpenAI-compatible LLM endpoint with
the same env contract as willhaben-plus: `LLM_API_BASE_URL`
(default `http://localhost:11434/v1`), `LLM_API_KEY` (default `any-string`),
`LLM_MODEL` (default `qwen2.5-coder-14b`). Works with Ollama or llama.cpp.

**What works:**
- `src/curator.py` calls `/chat/completions` (system + user messages,
  temperature 0.1), same as `core/engine/matcher.py` in willhaben-plus.
- `llm_available()` checks `{base}/models`; prefers the configured model.
- `run_pipeline.sh` health check uses `$LLM_API_BASE_URL/models`.
- 33 unit tests pass, incl. a mock chat/completions round-trip.

**Next steps:**
- Run the LLM (e.g. `ollama pull qwen2.5-coder:14b` + `ollama serve`, or the
  llama.cpp `llama-server`) and re-run the pipeline for LLM-enriched scores.
- Note: the `NLMatcher` reference implementation for feature #4 lives at
  `willhaben-plus/core/engine/matcher.py`.

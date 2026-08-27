# Feature #9 — Safe internet access for local agents

**Status:** in-progress
**Priority:** high
**Area:** process, tooling

## Description

The local LLM agent (qwen3-coder:30b via Ollama) needs internet access for a
day-long networking-for-job-search task, but it must never be able to
compromise the host machine. Port the proven fleahound security pattern into
this repo:

1. **DDG search bridge** (`scripts/tools/agent_search.py`) — the agent's only
   sanctioned internet path. Mock-by-default: without `--live`, no network
   calls happen (structural safety, not behavioral). Politeness delay, result
   cap, JSON output, no API keys, $0 cost.
2. **safe_install** (`scripts/tools/safe_install.py`) — isolated package
   installation (Docker → pip `--dry-run` + hash pinning → ephemeral venv) so
   a hallucinated/malicious package can never touch the system Python.
3. **audit_packages** (`scripts/tools/audit_packages.py`) — three-layer
   defense: PyPI existence check, project allowlist, hash verification.
4. **opencode.json** — point the agent at `ollama/qwen3-coder:30b-vram` (the
   VRAM-capped local model) and restrict permissions: bash `curl`/`wget`/
   `pip install` denied; only the search bridge and repo-local commands
   allowed; `webfetch` denied.
5. **AGENTS.md** — document the safe-internet rules so every future agent
   session follows them.

## Why VRAM-capped model

- GPU: RTX 4080 16 GB. Firefox/desktop baseline ~1.3 GB, game (Oxygen Not
  Included) needs ~2 GB → model budget ≤ ~12.3 GB.
- `qwen3-coder:30b` full offload = ~13.6 GB ❌ (OOM with game).
- `gpt-oss:20b` full offload = ~12.5 GB ❌ (only ~0.5 GB margin).
- `qwen3-coder:30b-vram` (num_gpu=33, ctx=16384) = **10.85 GB, 76.5 tok/s,
  3.75 GB free** ✅ — higher quality model AND more gaming headroom than
  gpt-oss:20b. Created via `ollama create` from a Modelfile with
  `PARAMETER num_gpu 33` + `PARAMETER num_ctx 16384`.

## Implementation

- `scripts/tools/agent_search.py` — `-m/--message`, `--max-results`,
  `--delay`, `--live` (required for real network), JSON output.
- `scripts/tools/safe_install.py` — `python3 scripts/tools/safe_install.py <pkg>`
  or `-r requirements.txt`; tries Docker first, then dry-run+hashes.
- `scripts/tools/audit_packages.py` — `check`, `freeze`, `hash-check`,
  `allowlist-init`, `allowlist-check`, `safety-scan`, `audit-venv`,
  `audit-requirements`.
- `opencode.json` — model `ollama/qwen3-coder:30b-vram`, permission rules
  (deny network bash, allow git + repo scripts + venv python).
- `.venv/` created with `ddgs` + `rich` for the tools (gitignored).

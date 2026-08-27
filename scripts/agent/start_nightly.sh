#!/usr/bin/env bash
# start_nightly.sh — launch the job-search agent overnight with full VRAM.
#
# Run this when the computer is idle (no game, no heavy desktop apps) so the
# model can use more GPU layers and a bigger context window:
#   bash scripts/agent/start_nightly.sh                 # 8h budget
#   BUDGET_SECONDS=36000 bash scripts/agent/start_nightly.sh
#
# Uses ollama/qwen3-coder:30b-nightly (num_gpu=45, ctx=32768, ~13.3 GB VRAM).
# Verify the model fits BEFORE starting: with the game closed, ~14.9 GB are
# free, so it should load; if it OOMs, fall back to the game-safe agent
# variant with MODEL=ollama/qwen3-coder:30b-agent.
#
# Anti-hallucination is STRUCTURAL: the driver runs scripts/agent/audit_links.py
# after every cycle, stripping any deliverable line whose URL is dead or
# unverifiable, and logging removals to logs/link-audit.log.
set -u
cd "$(dirname "$0")/../.."
export MODEL="${MODEL:-ollama/qwen3-coder:30b-nightly}"
echo "[nightly] model=${MODEL} — verify it loads:"
curl -sf http://127.0.0.1:11434/api/generate -d "{\"model\":\"${MODEL#ollama/}\",\"prompt\":\"hi\",\"stream\":false,\"options\":{\"num_predict\":2}}" \
  >/dev/null 2>&1 && echo "[nightly] model OK" || echo "[nightly] WARNING: model load failed — check VRAM (game closed?)"
exec bash scripts/agent/day_agent_driver.sh

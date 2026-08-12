#!/usr/bin/env bash
#
# run_pipeline.sh — orchestrate the full job curation pipeline on Arch Linux.
#
# Stages: fetcher -> curator -> organizer -> dashboard
# Artifacts: output/raw_jobs.json -> output/scored_jobs.json
#            -> output/prioritized_leads.md (+ logs/dashboard.md dev log)
#
# Usage:
#   ./src/run_pipeline.sh                # full pipeline with LLM enrichment (if Ollama runs)
#   ./src/run_pipeline.sh --no-llm       # skip local LLM enrichment
#   ./src/run_pipeline.sh --verbose      # detailed per-stage logging to stderr
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(dirname "$SCRIPT_DIR")"
OUTPUT_DIR="$REPO_ROOT/output"
LOGS_DIR="$REPO_ROOT/logs"

cd "$REPO_ROOT"

VERBOSE_FLAG=""
NO_LLM_FLAG=""
for arg in "$@"; do
  case "$arg" in
    --no-llm) NO_LLM_FLAG="--no-llm" ;;
    --verbose) VERBOSE_FLAG="--verbose" ;;
    *) echo "WARNING: ignoring unknown argument: $arg" >&2 ;;
  esac
done

if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 not found on PATH." >&2
  exit 1
fi

if ! command -v curl >/dev/null 2>&1; then
  echo "WARNING: curl not found; skipping Ollama health check." >&2
fi

LLM_BASE_URL="${LLM_API_BASE_URL:-http://localhost:11434/v1}"

mkdir -p "$OUTPUT_DIR" "$LOGS_DIR"

if curl -fsS --max-time 3 "$LLM_BASE_URL/models" >/dev/null 2>&1; then
  echo "[pipeline] LLM reachable at $LLM_BASE_URL (model: ${LLM_MODEL:-qwen2.5-coder:7b-64k})."
else
  echo "[pipeline] LLM not reachable; curator will use rule-based scoring." >&2
fi

echo "[pipeline] Stage 1/4: fetch raw listings"
python3 src/fetcher.py $VERBOSE_FLAG

echo "[pipeline] Stage 2/4: curate and score"
python3 src/curator.py $NO_LLM_FLAG $VERBOSE_FLAG

echo "[pipeline] Stage 3/4: organize into prioritized leads"
python3 src/organizer.py $VERBOSE_FLAG

echo "[pipeline] Stage 4/4: render dashboard dev log"
python3 src/dashboard.py $VERBOSE_FLAG

echo "[pipeline] Done. Leads: $OUTPUT_DIR/prioritized_leads.md | Dev log: $LOGS_DIR/dashboard.md"
echo "[pipeline] Interactive view: python3 scripts/tools/issue_tui.py"

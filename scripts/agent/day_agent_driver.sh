#!/usr/bin/env bash
# day_agent_driver.sh — run the day-long job-search agent in restart cycles.
#
# Why restarts: the agent works in bounded sessions (fresh context each cycle)
# so it never degrades from a full context window. Files are the durable
# memory: the agent must persist state to docs/networking/checkpoint.md before
# ending each cycle, and the next cycle resumes by reading it.
#
# Usage:
#   bash scripts/agent/day_agent_driver.sh                # 8h budget
#   BUDGET_SECONDS=36000 bash scripts/agent/day_agent_driver.sh
#
# Each cycle ends when the agent finishes a coherent chunk; the driver then
# safety-commits and restarts. A sentinel file (docs/networking/DONE) written
# by the agent stops the loop early.
set -u

cd "$(dirname "$0")/../.."          # staging repo root
MODEL="${MODEL:-ollama/qwen3-coder:30b-agent}"
MISSION="docs/agent-mission.md"
SENTINEL="docs/networking/DONE"
DRIVER_LOG="logs/driver.log"
RUN_LOG="logs/agent-run.jsonl"
CYCLE_TIMEOUT_S="${CYCLE_TIMEOUT_S:-7200}"   # per-cycle hard cap (2h)
BUDGET_SECONDS="${BUDGET_SECONDS:-28800}"    # total budget (8h)
MIN_CYCLE_S="${MIN_CYCLE_S:-300}"            # cycles shorter than this are flagged
START=$(date +%s)

mkdir -p logs
log() { echo "[driver] $(date -Is) $*" | tee -a "$DRIVER_LOG"; }

log "start budget=${BUDGET_SECONDS}s model=${MODEL}"
cycle=0
prev_short=0

while true; do
  if [ -f "$SENTINEL" ]; then
    log "sentinel found (docs/networking/DONE) — agent finished early"
    break
  fi
  elapsed=$(( $(date +%s) - START ))
  if [ "$elapsed" -ge "$BUDGET_SECONDS" ]; then
    log "budget exhausted (${elapsed}s) — stopping"
    break
  fi
  cycle=$((cycle + 1))
  cycle_start=$(date +%s)
  log "cycle ${cycle} start (elapsed=${elapsed}s)"

  # If the previous cycle was a near no-op, tell the next one to actually work.
  if [ "$prev_short" = "1" ]; then
    NUDGE=" NOTE: your previous cycle ended in under ${MIN_CYCLE_S}s without substantial work — do real research this time, do not stop after a single small step."
  else
    NUDGE=""
  fi

  timeout "$CYCLE_TIMEOUT_S" opencode run --model "$MODEL" --format json \
    "You are resuming a day-long job-search investigation in this staging worktree (branch: staging). Start by reading docs/agent-mission.md and docs/networking/checkpoint.md — create checkpoint.md with your plan and current state if it does not exist. Then WORK CONTINUOUSLY for a long stretch: research many companies via the DDG search bridge (.venv/bin/python scripts/tools/agent_search.py -m \"query\" --live), write findings to docs/networking/ immediately, append telemetry to logs/hourly_audit.log, and commit to the staging branch as you go. Do NOT stop after one or two tasks — keep going through your research backlog for a sustained session. Only when you have made substantial progress (or the session genuinely cannot continue) update checkpoint.md with your exact resume state and finish.${NUDGE}" \
    --file "$MISSION" >> "$RUN_LOG" 2>&1
  rc=$?
  cycle_dur=$(( $(date +%s) - cycle_start ))
  prev_short=0
  if [ "$cycle_dur" -lt "$MIN_CYCLE_S" ]; then
    prev_short=1
    log "cycle ${cycle} end rc=${rc} dur=${cycle_dur}s WARNING: too short (<${MIN_CYCLE_S}s) — near no-op"
  else
    log "cycle ${cycle} end rc=${rc} dur=${cycle_dur}s"
  fi

  # STRUCTURAL ANTI-HALLUCINATION: strip dead links from deliverables after
  # every cycle, independent of the agent's judgment. The agent has proven
  # it will fabricate URLs even when told not to; this cannot be left to
  # behavior. --check-only run is logged, then the strip run fixes files.
  python3 scripts/agent/audit_links.py --check-only >> "$DRIVER_LOG" 2>&1 || true
  python3 scripts/agent/audit_links.py >> "$DRIVER_LOG" 2>&1 || true

  # Safety commit of everything the agent persisted this cycle.
  git add -A >/dev/null 2>&1
  git commit -m "chore: agent cycle ${cycle} checkpoint" --allow-empty >/dev/null 2>&1
  sleep 5
done

log "done (cycles=${cycle}, elapsed=$(( $(date +%s) - START ))s)"

"""Shared pipeline status, heartbeat, and logging helpers.

Like src/schema.py, this is shared infrastructure. The stage modules
(fetcher/curator/organizer/dashboard) import it but never import each other.
"""

from __future__ import annotations

import json
import logging
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

REPO_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = REPO_ROOT / "output"
LOGS_DIR = REPO_ROOT / "logs"
PIPELINE_STATE_PATH = OUTPUT_DIR / "pipeline_state.json"


def stamp() -> str:
    """Return an ISO-8601 timestamp with second precision."""
    return datetime.now().isoformat(timespec="seconds")


def git_info() -> Dict[str, str]:
    """Best-effort short commit and branch of the checkout producing a run.

    Lets the dashboard and review site identify exactly which build produced
    an artifact, without a manual version counter. Returns {} outside a git
    repo or when git is unavailable.
    """
    info: Dict[str, str] = {}
    for name, args in (
        ("commit", ["rev-parse", "--short", "HEAD"]),
        ("branch", ["rev-parse", "--abbrev-ref", "HEAD"]),
    ):
        try:
            result = subprocess.run(
                ["git", *args],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if result.returncode == 0 and result.stdout.strip():
                info[name] = result.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return info


def setup_logging(stage: str, verbose: bool = False) -> logging.Logger:
    """Configure a per-stage logger.

    Writes INFO (and DEBUG when verbose) to logs/<stage>.log; prints only
    WARNING+ to stderr by default, so long-running stages stay quiet unless
    --verbose is passed.
    """
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(stage)
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()
    logger.propagate = False

    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    file_handler = logging.FileHandler(LOGS_DIR / f"{stage}.log", encoding="utf-8")
    file_handler.setFormatter(formatter)
    file_handler.setLevel(logging.DEBUG if verbose else logging.INFO)
    logger.addHandler(file_handler)

    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(logging.Formatter("%(message)s"))
    console.setLevel(logging.DEBUG if verbose else logging.WARNING)
    logger.addHandler(console)
    return logger


def load_state(path: Path = PIPELINE_STATE_PATH) -> Dict[str, Any]:
    """Load the pipeline heartbeat state; returns {} if missing or invalid."""
    if not path.exists():
        return {}
    try:
        with path.open(encoding="utf-8") as handle:
            payload = json.load(handle)
        return payload if isinstance(payload, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def record_stage(
    stage: str,
    entry: Dict[str, Any],
    path: Path = PIPELINE_STATE_PATH,
) -> None:
    """Merge a stage heartbeat entry into the pipeline state file."""
    state = load_state(path)
    state[stage] = entry
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")

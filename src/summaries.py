"""Cached LLM offer summaries for the review tool (feature #6).

Generates a short "quick view" per offer (field, required skills, activities)
using the local LLM, cached in data/offer_summaries.json so revisits are
instant and the LLM is only called once per offer. Never raises: an
unavailable LLM or unparseable reply yields None.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Optional

from llm import chat
from schema import ScoredJob

REPO_ROOT = Path(__file__).resolve().parent.parent
PROMPT_PATH = REPO_ROOT / "prompts" / "offer_summary.md"
CACHE_PATH = REPO_ROOT / "data" / "offer_summaries.json"


def load_cache(path: Path = CACHE_PATH) -> Dict[str, Dict[str, Any]]:
    """Load cached summaries keyed by offer uid; empty dict if missing/invalid."""
    if not path.exists():
        return {}
    try:
        with path.open(encoding="utf-8") as handle:
            payload = json.load(handle)
        return payload if isinstance(payload, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def save_cache(cache: Dict[str, Dict[str, Any]], path: Path = CACHE_PATH) -> None:
    """Atomically persist the summary cache."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def parse_summary(text: Optional[str]) -> Optional[Dict[str, Any]]:
    """Extract the summary JSON object from an LLM reply; None if unparseable."""
    if not text:
        return None
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except (ValueError, json.JSONDecodeError):
        return None
    skills = data.get("required_skills")
    if not isinstance(skills, list):
        return None
    return {
        "field": str(data.get("field", "")),
        "required_skills": [str(s) for s in skills if s],
        "activities": str(data.get("activities", "")),
        "experience": str(data.get("experience", "")),
    }


def get_summary(
    job: ScoredJob,
    cache: Optional[Dict[str, Dict[str, Any]]] = None,
    model: Optional[str] = None,
    cache_path: Path = CACHE_PATH,
    ledger_path: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Return a summary for an offer, generating and caching it if needed.

    When ledger_path is set, a "summary" decision is appended to the decision
    ledger (only on generation, not on cache hits) for model comparison.
    """
    cache = cache if cache is not None else load_cache(cache_path)
    uid = job.raw.uid
    if uid in cache:
        return cache[uid]
    system = PROMPT_PATH.read_text(encoding="utf-8")
    user = (
        f"Job title: {job.raw.title}\n"
        f"Company: {job.raw.company}\n"
        f"Location: {job.raw.location}\n"
        f"Description:\n{job.raw.description[:4000]}\n"
    )
    text = chat(
        [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        model=model,
    )
    summary = parse_summary(text)
    if summary is not None:
        cache[uid] = summary
        save_cache(cache, cache_path)
        if ledger_path is not None and model:
            from decisionlog import append as log_decision
            from decisionlog import input_sha, run_id, stamp

            log_decision(
                {
                    "kind": "summary",
                    "run_id": run_id(),
                    "ts": stamp(),
                    "model": model,
                    "uid": uid,
                    "input_sha": input_sha(job),
                    "summary": summary,
                },
                ledger_path,
            )
    return summary

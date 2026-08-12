"""Feedback storage for the human-in-the-loop review tool (feature #4).

Records per-offer ratings and comments to a local JSON file — by default
data/feedback_fallback.json, the same file the issue_tui.py Feedback panel
reads, so collected labels appear in the familiar dev dashboard. Writes are
atomic (temp file + rename).

Each entry:
{
  "uid": "<source>:<external_id>", "source", "title", "company", "location",
  "url", "rating": "yes"|"no"|"maybe", "reason", "score_at_review",
  "tier_at_review", "created_at",
  "category": rating, "description": one-liner, "processed": 0
}

Ratings are upserted by uid: re-rating an offer keeps a single row (latest
wins), which the future rule-tuning step can consume as one label per offer.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from schema import ScoredJob

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FEEDBACK_PATH = REPO_ROOT / "data" / "feedback_fallback.json"
SCORED_JOBS_PATH = REPO_ROOT / "output" / "scored_jobs.json"

RATINGS = ("yes", "no", "maybe")


def load_feedback(path: Path = DEFAULT_FEEDBACK_PATH) -> List[Dict[str, Any]]:
    """Load ratings as a list of entries; empty list if missing or invalid."""
    if not path.exists():
        return []
    try:
        with path.open(encoding="utf-8") as handle:
            payload = json.load(handle)
        return payload if isinstance(payload, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def _save_feedback(entries: List[Dict[str, Any]], path: Path) -> None:
    """Atomically persist feedback entries via temp file + rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".feedback-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(entries, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def upsert_rating(
    job: ScoredJob,
    rating: str,
    reason: str = "",
    path: Path = DEFAULT_FEEDBACK_PATH,
) -> List[Dict[str, Any]]:
    """Record (or update) a rating for a scored offer; returns the new list."""
    if rating not in RATINGS:
        raise ValueError(f"rating must be one of {RATINGS}, got {rating!r}")
    raw = job.raw
    entry: Dict[str, Any] = {
        "uid": raw.uid,
        "source": raw.source,
        "title": raw.title,
        "company": raw.company,
        "location": raw.location,
        "url": raw.url,
        "rating": rating,
        "reason": reason,
        "score_at_review": job.score,
        "tier_at_review": job.tier,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "category": rating,
        "description": f"{rating} — {reason or 'no comment'}",
        "processed": 0,
    }
    entries = load_feedback(path)
    idx = next((i for i, e in enumerate(entries) if e.get("uid") == raw.uid), None)
    if idx is None:
        entries.append(entry)
    else:
        entries[idx] = entry
    _save_feedback(entries, path)
    return entries


def load_offers(path: Path = SCORED_JOBS_PATH) -> List[ScoredJob]:
    """Load kept scored offers; empty list if missing or invalid."""
    if not path.exists():
        return []
    try:
        with path.open(encoding="utf-8") as handle:
            payload = json.load(handle)
    except (json.JSONDecodeError, OSError):
        return []
    if not isinstance(payload, list):
        return []
    jobs = [ScoredJob.from_dict(entry) for entry in payload if isinstance(entry, dict)]
    return sorted((job for job in jobs if job.keep), key=lambda j: j.score, reverse=True)


def offers_with_ratings(feedback: List[Dict[str, Any]]) -> Dict[str, str]:
    """Map offer uid -> rating from a feedback list."""
    return {entry.get("uid"): entry.get("rating") for entry in feedback if entry.get("uid")}


def stats(feedback: List[Dict[str, Any]]) -> Dict[str, int]:
    """Count ratings by label."""
    counts = Counter(entry.get("rating") for entry in feedback)
    return {rating: counts.get(rating, 0) for rating in RATINGS}

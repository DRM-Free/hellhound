"""LLM relevance filter (Stage B of the curation funnel).

After deterministic scoring, classify offers as KEEP or DROP using criteria
that keyword rules cannot express (seniority fit, domain fit, country-anchored
remote, culture red flags), informed by the candidate's config, CV profile, and
prior review feedback. DROP offers are hidden from the review pool.

Offers are judged in batches (one LLM call per batch) to keep the run
fast. Verdicts are persisted to output/llm_filter.json for audit; missing
verdicts default to KEEP to avoid false negatives.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from llm import chat
from schema import ScoredJob

REPO_ROOT = Path(__file__).resolve().parent.parent
PROMPT_PATH = REPO_ROOT / "prompts" / "offer_filter.md"
FEEDBACK_PATH = REPO_ROOT / "data" / "feedback_fallback.json"
DEFAULT_OUTPUT = REPO_ROOT / "output" / "llm_filter.json"

DEFAULT_BATCH_SIZE = 8
DESC_LIMIT = 1200


def rejection_context(
    feedback_path: Path = FEEDBACK_PATH, max_items: Optional[int] = None
) -> List[Dict[str, str]]:
    """Load the candidate's prior review decisions as filter evidence."""
    from feedback import load_feedback

    entries = load_feedback(feedback_path)
    context: List[Dict[str, str]] = []
    for entry in entries:
        rating = str(entry.get("rating", ""))
        reason = (entry.get("reason") or "").strip()
        if not reason:
            reason = "(no comment)"
        context.append(
            {
                "rating": rating,
                "title": str(entry.get("title", ""))[:80],
                "reason": reason,
            }
        )
    if max_items is not None:
        context = context[-max_items:]
    return context


def _offer_dict(job: ScoredJob) -> Dict[str, Any]:
    raw = job.raw
    return {
        "uid": raw.uid,
        "title": raw.title,
        "company": raw.company,
        "location": raw.location,
        "posted_at": raw.posted_at,
        "description": raw.description[:DESC_LIMIT],
    }


def build_messages(
    batch: List[ScoredJob],
    prefs: Dict[str, Any],
    profile: Optional[Dict[str, Any]],
    context: List[Dict[str, str]],
) -> List[Dict[str, str]]:
    """Assemble the filter system + user messages for a batch of offers."""
    system = PROMPT_PATH.read_text(encoding="utf-8")
    profile = profile or {}
    candidate_summary = " ".join(
        filter(
            None,
            [
                "Mid-level candidate (~3 years experience).",
                "Skills: " + ", ".join(prefs.get("skills", [])),
                "Target roles: " + ", ".join(prefs.get("target_roles", [])),
                "Allowed locations: " + ", ".join(prefs.get("locations", {}).get("allowed", [])),
                "CV-derived skills: " + ", ".join(profile.get("skills", [])),
            ],
        )
    )
    user = json.dumps(
        {
            "candidate_summary": candidate_summary,
            "candidate_target_roles": prefs.get("target_roles", []),
            "candidate_skills": prefs.get("skills", []),
            "candidate_locations": prefs.get("locations", {}).get("allowed", []),
            "candidate_focus": prefs.get("focus", {}),
            "cv_profile": profile,
            "prior_feedback": context,
            "offers": [_offer_dict(job) for job in batch],
        },
        ensure_ascii=False,
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def parse_verdicts(
    text: Optional[str], batch: List[ScoredJob]
) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Extract verdicts/reasons from an LLM reply; missing verdicts default to KEEP."""
    valid = {"KEEP", "MAYBE", "DROP"}
    verdicts: Dict[str, str] = {job.raw.uid: "KEEP" for job in batch}
    reasons: Dict[str, str] = {}
    if not text:
        return verdicts, reasons
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        return verdicts, reasons
    try:
        data = json.loads(match.group(0))
    except (ValueError, json.JSONDecodeError):
        return verdicts, reasons
    v = data.get("verdicts", {})
    r = data.get("reasons", {})
    if isinstance(v, dict):
        for uid, verdict in v.items():
            if str(verdict).upper() in valid:
                verdicts[str(uid)] = str(verdict).upper()
    if isinstance(r, dict):
        for uid, reason in r.items():
            if isinstance(reason, str):
                reasons[str(uid)] = reason
    return verdicts, reasons


def filter_offers(
    jobs: List[ScoredJob],
    prefs: Dict[str, Any],
    profile: Optional[Dict[str, Any]] = None,
    model: Optional[str] = None,
    feedback_path: Path = FEEDBACK_PATH,
    batch_size: int = DEFAULT_BATCH_SIZE,
    output_path: Path = DEFAULT_OUTPUT,
) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Classify offers via the LLM; returns (uid -> verdict, uid -> reason)."""
    context = rejection_context(feedback_path)
    verdicts: Dict[str, str] = {}
    reasons: Dict[str, str] = {}
    for start in range(0, len(jobs), batch_size):
        batch = jobs[start : start + batch_size]
        messages = build_messages(batch, prefs, profile, context)
        text = chat(messages, model=model, temperature=0.0)
        batch_v, batch_r = parse_verdicts(text, batch)
        verdicts.update(batch_v)
        reasons.update(batch_r)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps({"verdicts": verdicts, "reasons": reasons}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return verdicts, reasons


def annotate(
    verdicts: Dict[str, str],
    reasons: Dict[str, str],
    jobs: List[ScoredJob],
) -> int:
    """Store each offer's agent verdict (KEEP/MAYBE/DROP) with a reason.

    The verdict is advisory metadata — it never changes `keep`. The review
    site applies it according to the chosen filtering level (no filter shows
    everything, moderate hides DROP, strict shows only KEEP). Returns the
    number of DROP verdicts.
    """
    flagged = 0
    for job in jobs:
        verdict = verdicts.get(job.raw.uid, "KEEP")
        job.llm_verdict = verdict
        job.llm_drop_reason = reasons.get(job.raw.uid, "")
        if verdict == "DROP":
            flagged += 1
    return flagged

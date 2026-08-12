#!/usr/bin/env python3
"""Review excluded offers with the local LLM to catch false exclusions.

Loads output/scored_jobs.json, takes the offers excluded from the review pool
(keep=False), and asks the local LLM (same stack as the curator) whether any
are plausibly relevant despite the exclusion. Writes a report to
output/excluded_review.md. Recalls the instruction file prompts/excluded_offers_review.md.

If there are no excluded offers, exits cleanly. If the LLM is unavailable,
degrades to a warning and exit code 0 (report not written).

Usage:
    python3 scripts/tools/review_excluded.py [--output output/excluded_review.md]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SRC_DIR = REPO_ROOT / "src"
sys.path.insert(0, str(SRC_DIR))

from llm import available, chat  # noqa: E402
from schema import ScoredJob  # noqa: E402

PROMPT_PATH = REPO_ROOT / "prompts" / "excluded_offers_review.md"
SCORED_JOBS_PATH = REPO_ROOT / "output" / "scored_jobs.json"
DEFAULT_OUTPUT = REPO_ROOT / "output" / "excluded_review.md"


def load_excluded(path: Path = SCORED_JOBS_PATH) -> List[ScoredJob]:
    """Load scored offers that were excluded from the review pool."""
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
    return [job for job in jobs if not job.keep]


def load_profile() -> Dict[str, Any]:
    """Load the CV-derived profile (empty if missing/unreadable)."""
    profile_path = REPO_ROOT / "output" / "cv_profile.json"
    if not profile_path.exists():
        return {}
    try:
        with profile_path.open(encoding="utf-8") as handle:
            return json.load(handle)
    except (json.JSONDecodeError, OSError):
        return {}


def build_messages(excluded: List[ScoredJob], profile: Dict[str, Any]) -> List[Dict[str, str]]:
    """Assemble the system + user messages from the instruction file and offers."""
    system = PROMPT_PATH.read_text(encoding="utf-8")
    items = []
    for job in excluded:
        raw = job.raw
        items.append(
            {
                "uid": raw.uid,
                "title": raw.title,
                "company": raw.company,
                "location": raw.location,
                "posted_at": raw.posted_at,
                "exclusion_reason": job.location_verdict,
                "description": raw.description[:2500],
            }
        )
    user = json.dumps(
        {
            "candidate_profile": profile,
            "excluded_offers": items,
        },
        ensure_ascii=False,
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def parse_findings(text: Optional[str]) -> List[Dict[str, Any]]:
    """Extract the findings JSON list from an LLM response; [] if unparseable."""
    if not text:
        return []
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        return []
    try:
        data = json.loads(match.group(0))
        findings = data.get("findings", [])
        return findings if isinstance(findings, list) else []
    except (ValueError, json.JSONDecodeError):
        return []


def render_report(findings: List[Dict[str, Any]], generated_at: str, reviewed: int) -> str:
    """Render the excluded-offers review as Markdown."""
    by_verdict: Dict[str, List[Dict[str, Any]]] = {}
    for finding in findings:
        by_verdict.setdefault(str(finding.get("verdict", "UNCERTAIN")).upper(), []).append(finding)
    order = ["KEEP", "UNCERTAIN", "DROP"]
    lines = [
        "# Excluded Offers Review",
        "",
        f"Generated: {generated_at}",
        f"Excluded offers reviewed: {reviewed}",
        "",
    ]
    for verdict in order:
        group = by_verdict.get(verdict, [])
        if not group:
            continue
        lines.append(f"## {verdict} ({len(group)})")
        lines.append("")
        for finding in group:
            lines.append(f"- **{finding.get('uid', '?')}** — {finding.get('reason', '')}")
        lines.append("")
    if not findings:
        lines.append("_No findings returned._")
    return "\n".join(lines)


def parse_args(argv: List[str]) -> argparse.Namespace:
    """Parse command-line arguments for the excluded-offers reviewer."""
    parser = argparse.ArgumentParser(description="Review excluded offers with the local LLM.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Report artifact path.")
    parser.add_argument("--prompt", type=Path, default=PROMPT_PATH, help="Instruction file path.")
    parser.add_argument("--scored", type=Path, default=SCORED_JOBS_PATH, help="Scored jobs artifact.")
    return parser.parse_args(argv)


def main(argv: List[str] | None = None) -> int:
    """CLI entry point for the excluded-offers reviewer."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    excluded = load_excluded(args.scored)
    if not excluded:
        print("No excluded offers to review.")
        return 0
    if not PROMPT_PATH.exists():
        print(f"Instruction file missing: {PROMPT_PATH}")
        return 1
    model = available()
    if not model:
        print("LLM unavailable; skipping excluded-offers review.")
        return 0
    profile = load_profile()
    messages = build_messages(excluded, profile)
    text = chat(messages, model=model)
    findings = parse_findings(text)
    report = render_report(findings, datetime.now().isoformat(timespec="seconds"), len(excluded))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report, encoding="utf-8")
    keeps = sum(1 for f in findings if str(f.get("verdict", "")).upper() == "KEEP")
    print(f"Reviewed {len(excluded)} excluded offers; KEEP-flagged {keeps}. Report: {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

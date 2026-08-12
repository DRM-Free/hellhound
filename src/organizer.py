"""Organizer stage: render curated results into prioritized Markdown leads.

Reads the curator artifact and produces a human-readable, prioritized list
that makes it easy to decide where to apply.

Artifact: output/prioritized_leads.md
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List

from schema import ScoredJob
from status import record_stage, setup_logging, stamp

REPO_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = REPO_ROOT / "output"
SCORED_JOBS_PATH = OUTPUT_DIR / "scored_jobs.json"
PRIORITIZED_LEADS_PATH = OUTPUT_DIR / "prioritized_leads.md"

TIER_LABELS = {"high": "High priority", "medium": "Worth considering", "low": "Lower priority"}
TIER_ORDER = ["high", "medium", "low"]


def load_scored_jobs(path: Path = SCORED_JOBS_PATH) -> List[ScoredJob]:
    """Load the curator artifact; returns empty list if missing or invalid."""
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    return [ScoredJob.from_dict(entry) for entry in payload]


def _format_job(job: ScoredJob) -> List[str]:
    """Format a single job as a Markdown list block."""
    raw = job.raw
    lines = [
        f"### {raw.title} @ {raw.company or 'unknown'}",
        f"- **Source:** {raw.source} | **Location:** {raw.location or 'not specified'}",
        f"- **Score:** {job.score:.1f} / 100 ({TIER_LABELS[job.tier]})",
    ]
    if job.matched_skills:
        lines.append(f"- **Matched skills:** {', '.join(job.matched_skills)}")
    if job.location_verdict:
        lines.append(f"- **Location verdict:** {job.location_verdict}")
    if job.anti_goal_flags:
        lines.append(f"- **Anti-goal flags:** {', '.join(job.anti_goal_flags)}")
    if job.llm_analysis:
        lines.append(f"- **Analysis:** {job.llm_analysis}")
    if raw.posted_at:
        lines.append(f"- **Posted:** {raw.posted_at}")
    if raw.url:
        lines.append(f"- **Apply:** [{raw.url}]({raw.url})")
    return lines


def render_markdown(jobs: List[ScoredJob], generated_at: str) -> str:
    """Render kept, prioritized jobs as a single Markdown document."""
    kept = [job for job in jobs if job.keep]
    by_tier: Dict[str, List[ScoredJob]] = defaultdict(list)
    for job in sorted(kept, key=lambda j: j.score, reverse=True):
        by_tier[job.tier].append(job)

    lines = [
        "# Prioritized Job Leads",
        "",
        f"Generated: {generated_at}",
        f"Total kept leads: {len(kept)}",
        "",
    ]
    for tier in TIER_ORDER:
        tier_jobs = by_tier.get(tier, [])
        if not tier_jobs:
            continue
        lines.append(f"## {TIER_LABELS[tier]} ({len(tier_jobs)})")
        lines.append("")
        for job in tier_jobs:
            lines.extend(_format_job(job))
            lines.append("")
    return "\n".join(lines)


def write_leads(markdown: str, path: Path = PRIORITIZED_LEADS_PATH) -> None:
    """Persist the prioritized leads Markdown artifact."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(markdown, encoding="utf-8")


def parse_args(argv: List[str]) -> argparse.Namespace:
    """Parse command-line arguments for the organizer stage."""
    parser = argparse.ArgumentParser(description="Render curated jobs into prioritized Markdown.")
    parser.add_argument("--input", type=Path, default=SCORED_JOBS_PATH, help="Scored jobs artifact.")
    parser.add_argument("--output", type=Path, default=PRIORITIZED_LEADS_PATH, help="Output artifact.")
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable DEBUG logging.")
    return parser.parse_args(argv)


def main(argv: List[str] | None = None) -> int:
    """CLI entry point for the organizer stage."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    setup_logging("organizer", args.verbose)
    started = time.monotonic()
    jobs = load_scored_jobs(args.input)
    if not jobs:
        print(f"No scored jobs found at {args.input}; run the curator first.")
        return 0
    markdown = render_markdown(jobs, datetime.now().isoformat(timespec="seconds"))
    write_leads(markdown, args.output)
    record_stage(
        "organizer",
        {
            "stage": "organizer",
            "status": "ok",
            "started": stamp(),
            "finished": stamp(),
            "duration_seconds": round(time.monotonic() - started, 1),
            "leads": len([job for job in jobs if job.keep]),
        },
    )
    print(f"Wrote prioritized leads to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

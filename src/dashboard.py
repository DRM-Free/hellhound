"""Dashboard stage: render pipeline health into a follow-able Markdown dashboard.

Reads stage heartbeats (output/pipeline_state.json), the human-task queue
(needs_input.json), version/changelog, and curated artifacts, then renders
output/dashboard.md so the user can follow the pipeline at a glance.

Artifact: output/dashboard.md
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from schema import ScoredJob
from status import LOGS_DIR, record_stage, setup_logging, stamp

REPO_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = REPO_ROOT / "output"
STATE_PATH = OUTPUT_DIR / "pipeline_state.json"
SCORED_JOBS_PATH = OUTPUT_DIR / "scored_jobs.json"
LEADS_PATH = OUTPUT_DIR / "prioritized_leads.md"
NEEDS_INPUT_PATH = REPO_ROOT / ".opencode" / "needs_input.json"
VERSION_PATH = REPO_ROOT / "VERSION"
CHANGELOG_PATH = REPO_ROOT / "CHANGELOG.md"
DASHBOARD_PATH = LOGS_DIR / "dashboard.md"
DASHBOARD_HISTORY_DIR = LOGS_DIR / "dashboard"

TIER_LABELS = {"high": "High priority", "medium": "Worth considering", "low": "Lower priority"}
STAGE_ORDER = ["fetcher", "curator", "organizer", "dashboard"]


def _read_json(path: Path) -> Any:
    """Read a JSON file defensively; returns [] or {} on any error."""
    if not path.exists():
        return {} if str(path).endswith("state.json") else []
    try:
        with path.open(encoding="utf-8") as handle:
            return json.load(handle)
    except (json.JSONDecodeError, OSError):
        return {} if str(path).endswith("state.json") else []


def load_version() -> str:
    """Read the VERSION file; returns 'unknown' if missing."""
    if VERSION_PATH.exists():
        return VERSION_PATH.read_text(encoding="utf-8").strip()
    return "unknown"


def load_changelog_tail(max_entries: int = 5) -> List[str]:
    """Return the most recent changelog sections as heading + first line."""
    if not CHANGELOG_PATH.exists():
        return []
    lines = CHANGELOG_PATH.read_text(encoding="utf-8").splitlines()
    sections: List[str] = []
    for line in lines:
        if line.startswith("## "):
            sections.append(line)
        if len(sections) >= max_entries:
            break
    return sections


def load_needs_input(path: Path = NEEDS_INPUT_PATH) -> List[Dict[str, Any]]:
    """Load the human-task queue as a list of items; empty list if missing."""
    payload = _read_json(path)
    if not isinstance(payload, list):
        return []
    return [item for item in payload if isinstance(item, dict)]


def load_top_leads(limit: int = 3) -> List[ScoredJob]:
    """Load the highest-scored kept leads for a quick summary."""
    payload = _read_json(SCORED_JOBS_PATH)
    if not isinstance(payload, list):
        return []
    jobs = [ScoredJob.from_dict(entry) for entry in payload if isinstance(entry, dict)]
    kept = sorted((j for j in jobs if j.keep), key=lambda j: j.score, reverse=True)
    return kept[:limit]


def overall_status(state: Dict[str, Any]) -> str:
    """Derive an overall pipeline status from stage heartbeats."""
    if not state:
        return "no runs yet"
    statuses = [entry.get("status") for entry in state.values() if isinstance(entry, dict)]
    if any(s == "error" for s in statuses):
        return "degraded"
    if any(s == "partial" for s in statuses):
        return "partial"
    return "healthy"


def render_dashboard(
    state: Dict[str, Any],
    version: str,
    generated_at: str,
    needs_path: Path = NEEDS_INPUT_PATH,
) -> str:
    """Render the dashboard markdown from pipeline state and artifacts."""
    fetcher = state.get("fetcher")
    commit = fetcher.get("commit") if isinstance(fetcher, dict) else None
    branch = fetcher.get("branch") if isinstance(fetcher, dict) else None
    build = f" (commit {commit}" + (f"@{branch}" if branch else "") + ")" if commit else ""
    lines = [
        "# Job Curator Dashboard",
        "",
        f"- **Version:** {version}{build}",
        f"- **Generated:** {generated_at}",
        f"- **Overall status:** {overall_status(state)}",
        "",
        "## Pipeline Stages",
        "",
        "| Stage | Status | Finished | Duration (s) | Detail |",
        "|---|---|---|---|---|",
    ]
    if not state:
        lines.append("| _no runs yet_ | | | | |")
    else:
        for stage in STAGE_ORDER:
            entry = state.get(stage)
            if not isinstance(entry, dict):
                continue
            detail = _stage_detail(stage, entry)
            lines.append(
                f"| {stage} | {entry.get('status', '?')} | {entry.get('finished', '')} "
                f"| {entry.get('duration_seconds', '')} | {detail} |"
            )
    lines.append("")

    platforms = _platform_health(state)
    lines.append("## Platform Health")
    lines.append("")
    lines.append("| Platform | Status | Jobs | Error |")
    lines.append("|---|---|---|---|")
    if not platforms:
        lines.append("| _no fetcher data yet_ | | | |")
    else:
        for name, info in platforms.items():
            lines.append(
                f"| {name} | {info.get('status', '?')} | {info.get('jobs', '')} "
                f"| {info.get('error', '') or '—'} |"
            )
    lines.append("")

    needs = load_needs_input(needs_path)
    open_items = [item for item in needs if not item.get("done")]
    lines.append("## Needs Input")
    lines.append("")
    if not open_items:
        lines.append("_No open items — nothing currently needs your input._")
    else:
        for item in open_items:
            lines.append(f"- **{item.get('id', '?')}** {item.get('title', 'untitled')}")
            notes = item.get("notes") or item.get("detail")
            if notes:
                lines.append(f"  - {notes}")
    lines.append("")

    top = load_top_leads()
    lines.append("## Top Leads")
    lines.append("")
    if not top:
        lines.append("_No curated leads yet — run the pipeline._")
    else:
        for job in top:
            raw = job.raw
            lines.append(
                f"- **[{raw.title} @ {raw.company or 'unknown'}]({raw.url})** "
                f"— {job.score:.1f} pts, {TIER_LABELS[job.tier]}, {raw.location or 'loc. n/a'}"
            )
    lines.append("")

    changelog = load_changelog_tail()
    if changelog:
        lines.append("## Recent Changes")
        lines.append("")
        lines.extend(f"- {section}" for section in changelog)
        lines.append("")

    return "\n".join(lines)


def _stage_detail(stage: str, entry: Dict[str, Any]) -> str:
    """Build a short human-readable detail column for a stage row."""
    if stage == "fetcher":
        return f"{entry.get('total_jobs', 0)} raw jobs"
    if stage == "curator":
        cv = "cv+" if entry.get("cv_profile") else ""
        flt = entry.get("llm_filter") or {}
        flt_note = f" llm-flag:{flt.get('flagged', 0)}" if flt.get("judged") else ""
        return f"{entry.get('kept', 0)} kept of {entry.get('jobs_in', 0)} (llm: {entry.get('llm', 'off')}) {cv}{flt_note}"
    if stage == "organizer":
        return f"{entry.get('leads', 0)} leads"
    return ""


def _platform_health(state: Dict[str, Any]) -> Dict[str, Any]:
    """Extract the per-platform health map from the fetcher heartbeat."""
    fetcher = state.get("fetcher")
    if isinstance(fetcher, dict) and isinstance(fetcher.get("platforms"), dict):
        return fetcher["platforms"]
    return {}


def mark_needs_input_done(item_id: str, path: Path = NEEDS_INPUT_PATH) -> bool:
    """Mark a needs-input item as done; returns True if an item was updated."""
    needs = load_needs_input(path)
    for item in needs:
        if item.get("id") == item_id:
            item["done"] = True
            path.write_text(json.dumps(needs, indent=2) + "\n", encoding="utf-8")
            return True
    return False


def write_dashboard(markdown: str, path: Path = DASHBOARD_PATH) -> None:
    """Persist the dashboard markdown artifact."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(markdown, encoding="utf-8")


def snapshot_path(when: datetime | None = None, history_dir: Path = DASHBOARD_HISTORY_DIR) -> Path:
    """Return the dated snapshot path for a dashboard dev log."""
    when = when or datetime.now()
    return history_dir / f"{when.strftime('%Y-%m-%d_%H%M%S')}.md"


def write_dashboard_snapshot(markdown: str, when: datetime | None = None) -> Path:
    """Archive a dashboard snapshot under logs/dashboard/ as a dev log."""
    path = snapshot_path(when)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(markdown, encoding="utf-8")
    return path


def parse_args(argv: List[str]) -> argparse.Namespace:
    """Parse command-line arguments for the dashboard stage."""
    parser = argparse.ArgumentParser(
        description="Render pipeline health into a Markdown dashboard dev log."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DASHBOARD_PATH,
        help="Current dashboard artifact path (default: logs/dashboard.md).",
    )
    parser.add_argument(
        "--no-snapshot",
        action="store_true",
        help="Skip archiving a dated snapshot under logs/dashboard/.",
    )
    parser.add_argument(
        "--done",
        type=str,
        default=None,
        metavar="ID",
        help="Mark a needs-input item (string id) as done and exit without rendering.",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable DEBUG logging.")
    return parser.parse_args(argv)


def main(argv: List[str] | None = None) -> int:
    """CLI entry point for the dashboard stage."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    setup_logging("dashboard", args.verbose)
    if args.done is not None:
        if mark_needs_input_done(args.done):
            print(f"Marked needs-input item #{args.done} as done.")
            return 0
        print(f"No needs-input item with id {args.done} found.")
        return 1

    started = time.monotonic()
    state = _read_json(STATE_PATH) if STATE_PATH.exists() else {}
    markdown = render_dashboard(
        state,
        load_version(),
        stamp(),
    )
    write_dashboard(markdown, args.output)
    snapshot = None if args.no_snapshot else write_dashboard_snapshot(markdown)
    record_stage(
        "dashboard",
        {
            "stage": "dashboard",
            "status": "ok",
            "started": stamp(),
            "finished": stamp(),
            "duration_seconds": round(time.monotonic() - started, 1),
            "artifact": str(args.output),
            "snapshot": str(snapshot) if snapshot else None,
        },
    )
    snapshot_note = f" + snapshot {snapshot}" if snapshot else ""
    print(f"Wrote dashboard to {args.output}{snapshot_note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

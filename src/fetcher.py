"""Fetcher stage: pull raw job listings from public platform endpoints.

Approved platforms are sourced from public RSS/API feeds with no
authentication. Each platform is wrapped in its own function with local
try/except handling so a broken endpoint never crashes the whole stage.

Artifact: output/raw_jobs.json
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import ssl
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable, Dict, List, Optional

from schema import RawJob
from status import git_info, record_stage, setup_logging, stamp

REPO_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = REPO_ROOT / "output"
RAW_JOBS_PATH = OUTPUT_DIR / "raw_jobs.json"

USER_AGENT = "JobCuratorPipeline/1.0 (personal automation; contact at repo owner)"
REQUEST_TIMEOUT = 20

PLATFORMS = {
    "weworkremotely": "https://weworkremotely.com/remote-jobs.rss",
    "weworkremotely-fullstack": "https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss",
    "weworkremotely-backend": "https://weworkremotely.com/categories/remote-back-end-programming-jobs.rss",
    "weworkremotely-devops": "https://weworkremotely.com/categories/remote-devops-sysadmin-jobs.rss",
    "weworkremotely-frontend": "https://weworkremotely.com/categories/remote-front-end-programming-jobs.rss",
    "weworkremotely-programming": "https://weworkremotely.com/categories/remote-programming-jobs.rss",
    "remotive": "https://remotive.com/api/remote-jobs",
    "landingjobs": "https://landing.jobs/api/v1/jobs",
}

_BLOCK_TAGS = {
    "p", "div", "li", "br", "tr", "section", "blockquote",
    "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "table",
}


class _TextExtractor(HTMLParser):
    """Collect readable text from HTML, inserting newlines at block breaks."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[tuple]) -> None:
        if tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def html_to_text(html: str) -> str:
    """Convert HTML to readable plain text; returns input unchanged if not HTML."""
    if not html or "<" not in html:
        return html
    try:
        parser = _TextExtractor()
        parser.feed(html)
        text = "".join(parser.parts)
    except Exception:  # noqa: BLE001 - malformed HTML must not crash ingestion
        return html
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text)
    return text.strip()


def _https_get(url: str) -> str:
    """Fetch a URL over HTTPS and return the response body as text."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    context = ssl.create_default_context()
    with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT, context=context) as response:
        return response.read().decode("utf-8", errors="replace")


def _split_wwr_title(title: str) -> tuple[str, str]:
    """Split a We Work Remotely title into (company, role).

    WWR RSS titles use the "Company: Role Title" format; the company is not
    otherwise provided in the feed.
    """
    if ":" in title:
        left, _, right = title.partition(":")
        if left.strip():
            return left.strip(), right.strip()
    return "", title.strip()


def _fetch_weworkremotely(url: str) -> List[RawJob]:
    """Parse the We Work Remotely RSS feed into raw jobs."""
    body = _https_get(url)
    root = ET.fromstring(body)
    jobs: List[RawJob] = []
    for item in root.iter("item"):
        link = item.findtext("link") or ""
        company, title = _split_wwr_title(item.findtext("title") or "")
        description = item.findtext("description") or ""
        pub_date = item.findtext("pubDate") or ""
        jobs.append(
            RawJob(
                source="weworkremotely",
                external_id=link,
                title=title,
                company=company,
                location="Remote",
                url=link.strip(),
                description=html_to_text(description.strip()),
                posted_at=pub_date.strip(),
            )
        )
    return jobs


def _fetch_remotive(url: str) -> List[RawJob]:
    """Parse the Remotive public JSON API into raw jobs."""
    body = _https_get(url)
    data = json.loads(body)
    jobs: List[RawJob] = []
    for entry in data.get("jobs", []):
        job_id = entry.get("id")
        jobs.append(
            RawJob(
                source="remotive",
                external_id=str(job_id),
                title=entry.get("title", ""),
                company=entry.get("company_name", ""),
                location=entry.get("candidate_required_location", ""),
                url=entry.get("url", ""),
                description=html_to_text(entry.get("description", "")),
                posted_at=entry.get("publication_date", ""),
                tags=[tag for tag in entry.get("tags", []) if tag],
            )
        )
    return jobs


def _fetch_landingjobs(url: str) -> List[RawJob]:
    """Parse the Landing.Jobs public API into raw jobs."""
    body = _https_get(url)
    posts = json.loads(body)
    jobs: List[RawJob] = []
    for entry in posts:
        job_id = entry.get("id")
        locations = entry.get("locations") or []
        if isinstance(locations, list):
            place_names = [
                loc.get("city") if isinstance(loc, dict) else str(loc)
                for loc in locations
                if (isinstance(loc, dict) and loc.get("city")) or not isinstance(loc, dict)
            ]
            location = ", ".join(place_names)
        else:
            location = str(locations or "")
        remote = "Remote" if entry.get("remote") else ""
        if location and remote:
            location = f"{location}, {remote}"
        elif remote:
            location = remote
        description = " ".join(
            text
            for text in (
                entry.get("role_description"),
                entry.get("main_requirements"),
                entry.get("nice_to_have"),
            )
            if isinstance(text, str)
        )
        jobs.append(
            RawJob(
                source="landingjobs",
                external_id=str(job_id),
                title=entry.get("title", ""),
                company="",
                location=location,
                url=entry.get("url", ""),
                description=html_to_text(description),
                posted_at=entry.get("published_at") or entry.get("created_at") or "",
                tags=[tag for tag in (entry.get("tags") or []) if tag],
            )
        )
    return jobs


FETCHERS: Dict[str, Callable[[str], List[RawJob]]] = {
    "weworkremotely": _fetch_weworkremotely,
    "weworkremotely-fullstack": _fetch_weworkremotely,
    "weworkremotely-backend": _fetch_weworkremotely,
    "weworkremotely-devops": _fetch_weworkremotely,
    "weworkremotely-frontend": _fetch_weworkremotely,
    "weworkremotely-programming": _fetch_weworkremotely,
    "remotive": _fetch_remotive,
    "landingjobs": _fetch_landingjobs,
}


def fetch_platform(name: str, logger: logging.Logger) -> List[RawJob]:
    """Fetch a single platform by name; returns partial or empty results on error."""
    if name not in PLATFORMS or name not in FETCHERS:
        logger.warning("  [skip] unknown platform: %s", name)
        return []
    try:
        jobs = FETCHERS[name](PLATFORMS[name])
        logger.info("  [ok] %s: %d jobs", name, len(jobs))
        return jobs
    except Exception as exc:  # noqa: BLE001 - upstream failure must not crash stage
        logger.error("  [error] %s: %s", name, exc)
        return []


def fetch_all(platforms: List[str], logger: logging.Logger) -> List[RawJob]:
    """Fetch the requested platforms and deduplicate by normalized UID."""
    seen: set = set()
    results: List[RawJob] = []
    for name in platforms:
        for job in fetch_platform(name, logger):
            uid = job.uid
            if uid in seen:
                continue
            seen.add(uid)
            results.append(job)
    return results


def fetch_with_heartbeat(
    platforms: List[str],
    logger: logging.Logger,
    max_age_days: Optional[int] = None,
) -> List[RawJob]:
    """Fetch platforms, capture per-platform status, and record a heartbeat.

    Returns the deduplicated raw jobs and merges per-platform results (status,
    job count, error message) into the pipeline state for the dashboard.
    """
    started = time.monotonic()
    seen: set = set()
    results: List[RawJob] = []
    platform_health: Dict[str, Dict[str, object]] = {}
    for name in platforms:
        try:
            jobs = FETCHERS[name](PLATFORMS[name]) if name in FETCHERS and name in PLATFORMS else []
            status = "skipped" if name not in FETCHERS or name not in PLATFORMS else "ok"
            error = "" if status == "ok" else "unknown platform"
            if status == "ok":
                logger.info("  [ok] %s: %d jobs", name, len(jobs))
        except Exception as exc:  # noqa: BLE001 - upstream failure must not crash stage
            logger.error("  [error] %s: %s", name, exc)
            jobs, status, error = [], "error", str(exc)
        platform_health[name] = {"status": status, "jobs": len(jobs), "error": error}
        for job in jobs:
            uid = job.uid
            if uid in seen:
                continue
            seen.add(uid)
            results.append(job)

    statuses = [p["status"] for p in platform_health.values()]
    if all(s == "ok" for s in statuses):
        overall = "ok"
    elif any(s == "ok" for s in statuses):
        overall = "partial"
    else:
        overall = "error"
    kept = filter_by_age(results, max_age_days)
    record_stage(
        "fetcher",
        {
            "stage": "fetcher",
            "status": overall,
            "started": stamp(),
            "finished": stamp(),
            "duration_seconds": round(time.monotonic() - started, 1),
            "total_jobs": len(kept),
            "fetched_jobs": len(results),
            "max_age_days": max_age_days,
            "platforms": platform_health,
            **git_info(),
        },
    )
    return kept


def age_days(posted_at: str) -> Optional[int]:
    """Return the age of a posted_at date in whole days, or None if unparseable.

    Accepts RFC 822 (RSS pubDate) and ISO-8601 formats.
    """
    from email.utils import parsedate_to_datetime

    if not posted_at:
        return None
    try:
        dt = parsedate_to_datetime(posted_at)
    except (TypeError, ValueError):
        pass
    else:
        if dt is not None:
            return (datetime.now(timezone.utc) - dt.astimezone(timezone.utc)).days
    try:
        dt = datetime.fromisoformat(posted_at.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - dt.astimezone(timezone.utc)).days


def filter_by_age(jobs: List[RawJob], max_age_days: Optional[int]) -> List[RawJob]:
    """Keep jobs at most max_age_days old; keeps unparseable dates (no false negatives)."""
    if not max_age_days:
        return jobs
    kept = []
    for job in jobs:
        age = age_days(job.posted_at)
        if age is None or age <= max_age_days:
            kept.append(job)
    return kept


def write_raw_jobs(jobs: List[RawJob], path: Path = RAW_JOBS_PATH) -> None:
    """Persist raw jobs to the fetcher artifact file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [job.to_dict() for job in jobs]
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def parse_args(argv: List[str]) -> argparse.Namespace:
    """Parse command-line arguments for the fetcher stage."""
    parser = argparse.ArgumentParser(description="Fetch raw job listings from approved platforms.")
    parser.add_argument(
        "--platforms",
        nargs="+",
        default=list(PLATFORMS),
        choices=list(PLATFORMS),
        help="Platforms to fetch (default: all).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=RAW_JOBS_PATH,
        help="Output artifact path.",
    )
    parser.add_argument(
        "--max-age-days",
        type=int,
        default=30,
        metavar="N",
        help="Only keep offers at most N days old (default 30; 0 keeps all).",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable DEBUG logging.")
    return parser.parse_args(argv)


def main(argv: List[str] | None = None) -> int:
    """CLI entry point for the fetcher stage."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    logger = setup_logging("fetcher", args.verbose)
    jobs = fetch_with_heartbeat(args.platforms, logger, args.max_age_days or None)
    write_raw_jobs(jobs, args.output)
    print(f"Wrote {len(jobs)} raw jobs to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

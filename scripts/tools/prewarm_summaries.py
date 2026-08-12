#!/usr/bin/env python3
"""Pre-generate LLM offer summaries in the background (feature #6).

Runs ahead of review time so the review UI reads cached summaries instantly
instead of generating them on display. Skips offers that already have a cached
summary (resumable/idempotent); new summaries are cached in
data/offer_summaries.json and logged to the decision ledger.

Run in the background, e.g.: nohup python3 scripts/tools/prewarm_summaries.py &

Usage:
    python3 scripts/tools/prewarm_summaries.py [--limit N] [--verbose]
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import List

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SRC_DIR = REPO_ROOT / "src"
sys.path.insert(0, str(SRC_DIR))

from decisionlog import LEDGER_PATH  # noqa: E402
from feedback import load_offers  # noqa: E402
from llm import available  # noqa: E402
from summaries import get_summary, load_cache  # noqa: E402


def _pending_offers(limit: int) -> List:
    """Kept offers that do not yet have a cached summary."""
    cache = load_cache()
    offers = load_offers()
    pending = [job for job in offers if job.raw.uid not in cache]
    return pending[:limit] if limit else pending


def parse_args(argv: List[str]) -> argparse.Namespace:
    """Parse command-line arguments for the summary prewarmer."""
    parser = argparse.ArgumentParser(description="Pre-generate offer summaries in the background.")
    parser.add_argument("--limit", type=int, default=0, help="Only summarize up to N offers.")
    parser.add_argument("-v", "--verbose", action="store_true", help="Print per-offer progress.")
    return parser.parse_args(argv)


def main(argv: List[str] | None = None) -> int:
    """CLI entry point for the summary prewarmer."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    model = available()
    if not model:
        print("LLM unavailable; nothing to prewarm.")
        return 0
    pending = _pending_offers(args.limit)
    if not pending:
        print("No offers need a summary (cache up to date).")
        return 0
    print(f"Summarizing {len(pending)} offers with {model} in the background...")
    done = 0
    for job in pending:
        summary = get_summary(job, model=model, ledger_path=LEDGER_PATH)
        if summary is not None:
            done += 1
            if args.verbose:
                print(f"  [{done}/{len(pending)}] {job.raw.title[:50]} -> {summary.get('field')}")
        else:
            print(f"  [skip] {job.raw.title[:50]} (LLM returned nothing)")
            time.sleep(0.5)
    print(f"Done: {done} new summaries cached.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

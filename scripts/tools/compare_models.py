#!/usr/bin/env python3
"""Compare models on historical decisions (decision ledger).

Reads data/llm_decisions.jsonl and lets you see which model made which
decision on which offers over time, so different models can be evaluated on
the same historical tasks.

Usage:
    python3 scripts/tools/compare_models.py                     # counts by kind
    python3 scripts/tools/compare_models.py --kind filter       # per-model counts
    python3 scripts/tools/compare_models.py --uid <uid>         # all decisions for one offer
    python3 scripts/tools/compare_models.py --kind filter --disagree  # model disagreements
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SRC_DIR = REPO_ROOT / "src"
sys.path.insert(0, str(SRC_DIR))

from decisionlog import LEDGER_PATH, compare, disagreements, iter_decisions  # noqa: E402

KINDS = ("filter", "enrichment", "summary")


def _summary(rows: List[Dict[str, Any]], kind: str) -> None:
    if not rows:
        print(f"No {kind} decisions recorded yet.")
        return
    per_model = Counter(r.get("model", "?") for r in rows)
    print(f"{kind} decisions: {len(rows)}")
    for model, count in per_model.most_common():
        print(f"  {model}: {count}")


def _show_uid(uid: str, kind: Optional[str]) -> None:
    groups = compare(kind=kind, uid=uid)
    if not groups:
        print(f"No decisions for {uid}.")
        return
    for (model, u, sha), decs in sorted(groups.items()):
        for d in decs:
            verdict = d.get("verdict") or f"score={d.get('llm_score', '?')}"
            reason = d.get("reason") or d.get("analysis") or ""
            print(f"  {model} [{d.get('ts', '')}] {u} ({sha}) {verdict} — {reason}")


def _show_disagreements(kind: str) -> None:
    found = disagreements(kind=kind)
    if not found:
        print(f"No disagreements between models for kind={kind}.")
        return
    print(f"{len(found)} tasks where models disagreed ({kind}):")
    for task in found:
        print(f"  {task['uid']} ({task['input_sha']})")
        for d in task["decisions"]:
            print(f"    {d.get('model', '?')} → {d.get('verdict')}: {d.get('reason', '')}")


def parse_args(argv: List[str]) -> argparse.Namespace:
    """Parse command-line arguments for the model comparison tool."""
    parser = argparse.ArgumentParser(description="Compare models on historical decisions.")
    parser.add_argument("--kind", choices=KINDS, default=None, help="Decision kind to focus on.")
    parser.add_argument("--uid", default=None, help="Offer uid to inspect.")
    parser.add_argument("--disagree", action="store_true", help="List tasks where models disagreed.")
    parser.add_argument("--ledger", type=Path, default=LEDGER_PATH, help="Ledger path.")
    return parser.parse_args(argv)


def main(argv: List[str] | None = None) -> int:
    """CLI entry point for the model comparison tool."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.uid:
        _show_uid(args.uid, args.kind)
        return 0
    if args.disagree:
        _show_disagreements(args.kind or "filter")
        return 0
    rows = list(iter_decisions(args.ledger))
    if args.kind:
        _summary([r for r in rows if r.get("kind") == args.kind], args.kind)
        return 0
    kinds = sorted({r.get("kind", "?") for r in rows})
    if not kinds:
        print("No decisions recorded yet.")
        return 0
    for kind in kinds:
        _summary([r for r in rows if r.get("kind") == kind], kind)
    return 0


if __name__ == "__main__":
    sys.exit(main())

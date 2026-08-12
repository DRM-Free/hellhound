"""Append-only ledger of LLM-driven decisions for later model comparison.

Every time the local LLM produces an output that influences curation or
review (filter verdict, score enrichment, offer summary), a line is appended
to data/llm_decisions.jsonl recording which model decided what on which offer
and when. This provenance lets different models be compared on historical
tasks: the same (uid, input_sha) evaluated by two models is the same task
decided by both.

The ledger is append-only and lives in gitignored data/.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
LEDGER_PATH = REPO_ROOT / "data" / "llm_decisions.jsonl"


def run_id() -> str:
    """A coarse run identifier (second precision)."""
    return datetime.now().strftime("%Y%m%dT%H%M%S")


def stamp() -> str:
    """Return an ISO-8601 timestamp with second precision."""
    return datetime.now().isoformat(timespec="seconds")


def input_sha(job: Any) -> str:
    """Stable fingerprint of an offer's text, so comparisons are task-fair."""
    raw = getattr(job, "raw", job)
    blob = json.dumps(
        {
            "uid": getattr(raw, "uid", ""),
            "title": getattr(raw, "title", ""),
            "company": getattr(raw, "company", ""),
            "location": getattr(raw, "location", ""),
            "description": (getattr(raw, "description", "") or "")[:4000],
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def append(entry: Dict[str, Any], path: Path = LEDGER_PATH) -> None:
    """Append one decision record as a JSON line."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def iter_decisions(path: Path = LEDGER_PATH) -> Iterator[Dict[str, Any]]:
    """Yield decision records in append order, skipping malformed lines."""
    if not path.exists():
        return
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def decisions_for(
    uid: str,
    kind: Optional[str] = None,
    path: Path = LEDGER_PATH,
) -> List[Dict[str, Any]]:
    """All recorded decisions for one offer (optionally filtered by kind)."""
    return [
        d
        for d in iter_decisions(path)
        if d.get("uid") == uid and (kind is None or d.get("kind") == kind)
    ]


def compare(
    kind: Optional[str] = None,
    uid: Optional[str] = None,
    path: Path = LEDGER_PATH,
) -> Dict[Tuple[str, str, str], List[Dict[str, Any]]]:
    """Group decisions by (model, uid, input_sha) for side-by-side comparison."""
    groups: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = {}
    for d in iter_decisions(path):
        if kind and d.get("kind") != kind:
            continue
        if uid and d.get("uid") != uid:
            continue
        key = (d.get("model", "?"), d.get("uid", "?"), d.get("input_sha", "?"))
        groups.setdefault(key, []).append(d)
    return groups


def disagreements(kind: str = "filter", path: Path = LEDGER_PATH) -> List[Dict[str, Any]]:
    """Tasks where two or more models reached different verdicts."""
    tasks: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for d in iter_decisions(path):
        if d.get("kind") != kind:
            continue
        key = (d.get("uid", "?"), d.get("input_sha", "?"))
        tasks.setdefault(key, []).append(d)
    out: List[Dict[str, Any]] = []
    for key, decs in tasks.items():
        verdicts = {d.get("verdict") for d in decs if d.get("verdict")}
        models = {d.get("model") for d in decs}
        if len(verdicts) > 1 and len(models) > 1:
            out.append({"uid": key[0], "input_sha": key[1], "decisions": decs})
    return out

#!/usr/bin/env python3
"""
Structural link audit for agent deliverables (anti-hallucination enforcement).

The agent has repeatedly fabricated Meetup/event URLs (e.g. Vienna-X-Meetup
templates) even when told not to — behavioral rules are not enough. This
script runs on the DRIVER side after every cycle and:

1. Scans docs/networking/*.md for URLs.
2. Verifies each via the search bridge's soft-404-aware verifier
   (scripts/tools/agent_search.py --verify-url semantics, inlined here so
   this script has no external dependency on the agent's venv).
3. REMOVES every line that references a dead/unverifiable URL from the
   deliverable files (events.md, leads.md, vienna_companies.md, summaries).
   Lines with NO URL are always kept — small companies legitimately have no
   website, and their absence of a URL is not evidence of fabrication.
4. Writes logs/link-audit.log with what was removed, and exits non-zero if
   any dead link was found (so the driver logs it as a finding).

Usage:
    python3 scripts/agent/audit_links.py                # audit + strip
    python3 scripts/agent/audit_links.py --check-only   # report only, no strip
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
NETWORKING = REPO / "docs" / "networking"
LOG = REPO / "logs" / "link-audit.log"

URL_RE = re.compile(r"https?://[^\s)\]>\"'`]+")


def clean_url(u: str) -> str:
    """Strip trailing punctuation (commas, periods, parens) from a URL."""
    return u.rstrip(".,;:!?")

_TITLE_404_MARKERS = [
    "group not found", "page not found", "does not exist", "doesn't exist",
    "not found", "no longer available", "has been removed", "404",
]

# Files that must only contain verified links (stripped on dead links).
TARGET_FILES = [
    "events.md",
    "leads.md",
    "vienna_companies.md",
    "summary-2026-08-27.md",
]


def verify_url(url: str, timeout: float = 15.0) -> dict:
    """Soft-404-aware URL check (same semantics as agent_search --verify-url)."""
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 (hellhound-link-audit)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(65536).decode("utf-8", errors="replace").lower()
            status = getattr(resp, "status", 200)
            final_url = resp.geturl()
    except Exception as exc:
        return {"ok": False, "status": 0, "error": str(exc)[:120]}
    title = ""
    m = re.search(r"<title[^>]*>(.*?)</title>", body, re.S | re.I)
    if m:
        title = m.group(1).strip()[:160]
    hits = [x for x in _TITLE_404_MARKERS if x in title.lower()]
    return {"ok": status == 200 and not hits, "status": status,
            "title": title, "soft404": hits[:3]}


def audit(check_only: bool = False) -> int:
    """Audit all deliverable files; strip dead-link lines unless check-only."""
    LOG.parent.mkdir(parents=True, exist_ok=True)
    lines_out: list[str] = []
    dead_found = 0
    ok_found = 0
    errors: list[str] = []

    for fname in TARGET_FILES:
        path = NETWORKING / fname
        if not path.exists():
            continue
        kept: list[str] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            urls = [clean_url(u) for u in URL_RE.findall(line)]
            if not urls:
                kept.append(line)
                continue
            results = [verify_url(u) for u in urls]
            good = all(r["ok"] for r in results)
            if good:
                ok_found += len(urls)
                kept.append(line)
            else:
                dead_found += len(urls)
                for u, r in zip(urls, results):
                    err = r.get("error") or (r.get("soft404") or [f"status {r['status']}"])
                    errors.append(f"{fname}: DEAD {u} ({err})")
                # Drop the whole line if ANY url on it is dead.
        if not check_only and len(kept) != len(path.read_text(encoding="utf-8").splitlines()):
            path.write_text("\n".join(kept) + ("\n" if kept else ""), encoding="utf-8")
        lines_out.extend(errors)

    entry = {
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "ok": ok_found,
        "dead_removed": dead_found,
        "errors": errors[:50],
        "check_only": check_only,
    }
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, indent=1) + "\n")

    print(f"link-audit: ok={ok_found} dead={dead_found} "
          f"({'check-only, would remove' if check_only else 'stripped'})")
    for e in errors[:30]:
        print(f"  {e}")
    return 1 if dead_found else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Structural link audit for deliverables")
    parser.add_argument("--check-only", action="store_true", help="Report only, don't strip")
    args = parser.parse_args()
    sys.exit(audit(check_only=args.check_only))

#!/usr/bin/env python3
"""
DuckDuckGo search bridge for the local agent (Feature #9).

The agent's ONLY sanctioned internet path. Ported from the fleahound project
(scripts/audit/audit_search.py + scripts/tools/discover_asins_search.py
safety doctrine) so a local agent can research the web without ever
compromising the host machine:

- Mock-by-default: without ``--live`` NO network call happens. This is
  structural safety, not a behavioral promise.
- Politeness delay between queries (DDG is scraper-friendly, we stay gentle).
- Result cap (default 10) — bounded output for the agent.
- JSON output on stdout for easy consumption.
- No API keys, no cost.

Usage::

    python3 scripts/tools/agent_search.py -m "query"                 # NO-OP (mock)
    python3 scripts/tools/agent_search.py -m "query" --live          # real search
    python3 scripts/tools/agent_search.py -m "query" --live --max-results 5
    python3 scripts/tools/agent_search.py -m "a b" --live --delay 2.0
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

try:
    from ddgs import DDGS
except ImportError:
    try:
        from duckduckgo_search import DDGS
    except ImportError:
        # Self-heal: re-exec with the project tools venv if it exists, so the
        # agent never has to remember to prefix .venv/bin/python. Falls back
        # to a clear error otherwise.
        _here = Path(__file__).resolve().parent
        _venv_python = _here.parent.parent / ".venv" / "bin" / "python"
        if _venv_python.exists():
            os.execv(str(_venv_python), [str(_venv_python), str(Path(__file__).resolve()), *sys.argv[1:]])
        print(
            "ERROR: ddgs not installed and no .venv found. Create the tools venv:\n"
            "  python3 -m venv .venv && .venv/bin/pip install ddgs",
            file=sys.stderr,
        )
        sys.exit(1)


def search(query: str, max_results: int = 10) -> list[dict[str, Any]]:
    """Run a DuckDuckGo text search and return structured results."""
    try:
        with DDGS() as s:
            results = list(s.text(query, max_results=max_results))
        return results
    except Exception as e:
        return [{"error": str(e)}]


def format_response(results: list[dict[str, Any]], query: str) -> dict[str, Any]:
    """Build the JSON output with a human-readable summary + structured data."""
    if not results:
        return {"response": "No results found.", "results": []}

    if "error" in results[0]:
        return {"response": f"Search error: {results[0]['error']}", "results": []}

    top = results[0]
    summary = (
        f"Found {len(results)} results for \"{query}\". "
        f"Top: {top.get('title', '?')} — {top.get('href', '?')}"
    )
    return {"response": summary, "results": results}


# Soft-404 markers: pages that return HTTP 200 but do not actually exist
# (Meetup returns "Group not found" with status 200, etc.). A hit on any
# marker in the page TITLE means the URL must NOT be treated as verified.
# Body-only markers are weaker (footers/JS mention "not found" innocently),
# so the bare `404`/`not found` markers are title-only.
_TITLE_404_MARKERS = [
    "group not found",
    "page not found",
    "does not exist",
    "doesn't exist",
    "not found",
    "no longer available",
    "has been removed",
    "404",
]


def verify_url(url: str, timeout: float = 15.0) -> dict[str, Any]:
    """Verify a URL actually resolves to real content (soft-404 aware).

    Follows redirects, fetches a bounded amount of HTML, and reports the
    final status, title, and whether any soft-404 marker appeared. Used by
    the agent to check links before recording them as leads/events.
    """
    import urllib.request

    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (hellhound-agent-link-check)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            final_url = resp.geturl()
            status = getattr(resp, "status", 200)
            # Bounded read (first 64 KiB) so heavy pages don't stall us.
            body = resp.read(65536).decode("utf-8", errors="replace").lower()
    except Exception as exc:
        return {"url": url, "status": 0, "ok": False, "error": str(exc)[:200]}

    title = ""
    t_match = __import__("re").search(r"<title[^>]*>(.*?)</title>", body, __import__("re").S | __import__("re").I)
    if t_match:
        title = t_match.group(1).strip()[:160]
        title_lower = title.lower()
    else:
        title_lower = ""

    # Title markers are the reliable soft-404 signal; body markers are only
    # reported (never alone decisive) to avoid filename/hash false positives.
    hits = [m for m in _TITLE_404_MARKERS if m in title_lower]
    ok = status == 200 and not hits
    return {
        "url": url,
        "final_url": final_url,
        "status": status,
        "title": title,
        "soft404": hits[:5],
        "ok": ok,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="DuckDuckGo search bridge for the local agent (safe internet)"
    )
    parser.add_argument("-m", "--message", required=True, help="Search query")
    parser.add_argument(
        "--max-results", type=int, default=10, help="Max results (default 10)"
    )
    parser.add_argument(
        "--delay", type=float, default=1.5,
        help="Politeness delay between queries (default 1.5s)",
    )
    parser.add_argument(
        "--live", action="store_true",
        help="Make real DDG network calls. WITHOUT this, searches are a NO-OP.",
    )
    parser.add_argument(
        "--verify-url", type=str, default="",
        help="Instead of searching, verify this URL resolves to real content "
             "(soft-404 aware). Requires --live.",
    )
    args = parser.parse_args()

    if not args.live:
        print(json.dumps({
            "response": (
                f"MOCK MODE — no network call made. Re-run with --live for real "
                f"results (query: \"{args.message}\")"
            ),
            "results": [],
            "mock": True,
        }, indent=2))
        return

    if args.verify_url:
        print(json.dumps(verify_url(args.verify_url), indent=2))
        time.sleep(args.delay)
        return

    results = search(args.message, max_results=args.max_results)
    output = format_response(results, args.message)
    print(json.dumps(output, indent=2))

    # Keep politeness delay even on the last query when looping callers
    # re-invoke this tool repeatedly.
    time.sleep(args.delay)


if __name__ == "__main__":
    main()

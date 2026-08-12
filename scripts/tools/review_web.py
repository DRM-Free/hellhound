#!/usr/bin/env python3
"""Web reviewer for job offers — collect human labels to tune curation.

Serves a single-page UI (web/review.html) that presents scored offers one at
a time with Yes / Maybe / No plus an optional comment. Ratings are stored by
src/feedback.py into data/feedback_fallback.json (the file the issue_tui.py
Feedback panel reads) and will feed rule tuning (feature #4).

Stdlib-only: ThreadingHTTPServer. Local use only — bind to 127.0.0.1.

Usage:
    python3 scripts/tools/review_web.py [--port 8090] [--open]
"""

from __future__ import annotations

import argparse
import json
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SRC_DIR = REPO_ROOT / "src"
sys.path.insert(0, str(SRC_DIR))

from feedback import (  # noqa: E402
    load_feedback,
    load_offers,
    stats,
    upsert_rating,
)
from llm import available  # noqa: E402
from schema import ScoredJob  # noqa: E402
from status import git_info  # noqa: E402
from summaries import get_summary  # noqa: E402

WEB_DIR = REPO_ROOT / "web"
INDEX_PATH = WEB_DIR / "review.html"
VERSION_PATH = REPO_ROOT / "VERSION"

FEEDBACK_PATH = None  # set by create_server; overridable in tests
SCORED_PATH = None


class ReviewHandler(BaseHTTPRequestHandler):
    """Serves the review UI and the small JSON API."""

    def _send_json(self, payload: Any, status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self) -> None:
        body = INDEX_PATH.read_bytes()
        info = git_info()
        version = VERSION_PATH.read_text(encoding="utf-8").strip() if VERSION_PATH.exists() else "unknown"
        comment = f"<!-- build: v{version} ({info.get('commit', 'n/a')}) -->\n".encode()
        body = body.replace(b"<head>", b"<head>\n" + comment, 1)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_version(self) -> None:
        info = git_info()
        version = VERSION_PATH.read_text(encoding="utf-8").strip() if VERSION_PATH.exists() else "unknown"
        self._send_json(
            {
                "version": version,
                "commit": info.get("commit", "n/a"),
                "branch": info.get("branch", "n/a"),
            }
        )

    def _offer_payload(
        self, job: ScoredJob, rating: str | None, reason: str = ""
    ) -> Dict[str, Any]:
        raw = job.raw
        return {
            "uid": raw.uid,
            "title": raw.title,
            "company": raw.company,
            "location": raw.location,
            "source": raw.source,
            "url": raw.url,
            "score": job.score,
            "tier": job.tier,
            "matched_skills": job.matched_skills,
            "description": raw.description,
            "rating": rating,
            "reason": reason,
            "llm_verdict": job.llm_verdict or "",
            "llm_drop_reason": job.llm_drop_reason,
        }

    def do_GET(self) -> None:  # noqa: N802 - http.server API
        if self.path in ("/", "/index.html"):
            self._send_html()
            return
        if self.path == "/api/version":
            self._send_version()
            return
        if self.path == "/api/offers":
            feedback = load_feedback(FEEDBACK_PATH)
            by_uid = {entry.get("uid"): entry for entry in feedback if entry.get("uid")}
            offers = []
            for job in load_offers(SCORED_PATH):
                entry = by_uid.get(job.raw.uid)
                offers.append(
                    self._offer_payload(
                        job,
                        entry.get("rating") if entry else None,
                        entry.get("reason", "") if entry else "",
                    )
                )
            self._send_json(
                {
                    "total": len(offers),
                    "reviewed": len(by_uid),
                    "stats": stats(feedback),
                    "offers": offers,
                }
            )
            return
        self._send_json({"error": "not found"}, status=404)

    def do_POST(self) -> None:  # noqa: N802 - http.server API
        if self.path != "/api/rate" and self.path != "/api/summarize":
            self._send_json({"error": "not found"}, status=404)
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, json.JSONDecodeError):
            self._send_json({"error": "bad request"}, status=400)
            return

        if self.path == "/api/summarize":
            job = next((j for j in load_offers(SCORED_PATH) if j.raw.uid == payload.get("uid")), None)
            if job is None:
                self._send_json({"error": "unknown offer"}, status=400)
                return
            summary = get_summary(job, model=available())
            if summary is None:
                self._send_json({"error": "LLM unavailable"}, status=503)
                return
            self._send_json({"ok": True, "summary": summary})
            return

        uid = payload.get("uid")
        rating = payload.get("rating")
        reason = (payload.get("reason") or "").strip()
        job = next((j for j in load_offers(SCORED_PATH) if j.raw.uid == uid), None)
        if job is None or rating not in ("yes", "no", "maybe"):
            self._send_json({"error": "unknown offer or rating"}, status=400)
            return
        entries = upsert_rating(job, rating, reason, path=FEEDBACK_PATH)
        self._send_json({"ok": True, "reviewed": len(entries), "stats": stats(entries)})

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - stdlib signature
        print(f"[review_web] {self.address_string()} {format % args}")


def create_server(
    port: int,
    feedback_path: Path,
    scored_path: Path,
    host: str = "127.0.0.1",
) -> ThreadingHTTPServer:
    """Build and return a configured ThreadingHTTPServer (not yet started)."""
    global FEEDBACK_PATH, SCORED_PATH
    FEEDBACK_PATH = feedback_path
    SCORED_PATH = scored_path
    return ThreadingHTTPServer((host, port), ReviewHandler)


def parse_args(argv: List[str]) -> argparse.Namespace:
    """Parse command-line arguments for the review web server."""
    parser = argparse.ArgumentParser(description="Web reviewer for job offers.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default 127.0.0.1).")
    parser.add_argument("--port", type=int, default=8090, help="Bind port (default 8090).")
    parser.add_argument(
        "--feedback", type=Path, default=REPO_ROOT / "data" / "feedback_fallback.json"
    )
    parser.add_argument(
        "--scored", type=Path, default=REPO_ROOT / "output" / "scored_jobs.json"
    )
    parser.add_argument("--open", action="store_true", help="Open the UI in a browser.")
    return parser.parse_args(argv)


def main(argv: List[str] | None = None) -> int:
    """CLI entry point for the review web server."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    server = create_server(args.port, args.feedback, args.scored, args.host)
    url = f"http://{args.host}:{args.port}/"
    print(f"Job review UI: {url}  (Ctrl-C to stop)")
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

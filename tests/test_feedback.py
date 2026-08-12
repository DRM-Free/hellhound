"""Unit tests for feedback storage and the web review API."""

from __future__ import annotations

import importlib.util
import json
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import sys

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))

from feedback import (
    load_feedback,
    load_offers,
    offers_with_ratings,
    stats,
    upsert_rating,
)
from schema import RawJob, ScoredJob

PREFS_SCORE = {"role_weight": 30, "skill_weight": 40, "location_weight": 30}


def make_scored(external_id: str, title: str = "ML Engineer", score: float = 70.0, keep: bool = True) -> ScoredJob:
    job = ScoredJob(
        raw=RawJob(
            source="test",
            external_id=external_id,
            title=title,
            company="Acme",
            location="Remote EMEA",
            url=f"https://example.com/job/{external_id}",
            description="pytorch signal processing",
        ),
        score=score,
        tier="high" if score >= 70 else "medium",
        keep=keep,
    )
    return job


class FeedbackTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "feedback_fallback.json"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_load_missing(self) -> None:
        self.assertEqual(load_feedback(self.path), [])

    def test_upsert_adds_and_updates(self) -> None:
        upsert_rating(make_scored("1"), "yes", "great fit", path=self.path)
        self.assertEqual(len(load_feedback(self.path)), 1)
        upsert_rating(make_scored("1"), "no", "changed mind", path=self.path)
        entries = load_feedback(self.path)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["rating"], "no")
        self.assertEqual(entries[0]["reason"], "changed mind")

    def test_upsert_invalid_rating(self) -> None:
        with self.assertRaises(ValueError):
            upsert_rating(make_scored("1"), "leet", path=self.path)

    def test_entry_has_tui_compatible_fields(self) -> None:
        upsert_rating(make_scored("7"), "maybe", "later", path=self.path)
        entry = load_feedback(self.path)[0]
        self.assertEqual(entry["category"], "maybe")
        self.assertEqual(entry["processed"], 0)
        self.assertIn("title", entry)
        self.assertIn("created_at", entry)
        self.assertIn("score_at_review", entry)

    def test_stats(self) -> None:
        upsert_rating(make_scored("a"), "yes", path=self.path)
        upsert_rating(make_scored("b"), "yes", path=self.path)
        upsert_rating(make_scored("c"), "no", path=self.path)
        self.assertEqual(stats(load_feedback(self.path)), {"yes": 2, "no": 1, "maybe": 0})

    def test_load_offers_filters_non_kept_and_sorts(self) -> None:
        scored_path = Path(self.tmp.name) / "scored_jobs.json"
        scored_path.write_text(
            json.dumps(
                [
                    make_scored("low", score=40.0).to_dict(),
                    make_scored("high", score=90.0).to_dict(),
                    make_scored("dropped", score=99.0, keep=False).to_dict(),
                ]
            ),
            encoding="utf-8",
        )
        offers = load_offers(scored_path)
        uids = [o.raw.external_id for o in offers]
        self.assertEqual(uids, ["high", "low"])

    def test_offers_with_ratings(self) -> None:
        upsert_rating(make_scored("x"), "yes", path=self.path)
        mapping = offers_with_ratings(load_feedback(self.path))
        self.assertEqual(mapping["test:x"], "yes")


class ReviewWebTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.feedback = self.root / "feedback_fallback.json"
        self.scored = self.root / "scored_jobs.json"
        self.scored.write_text(
            json.dumps([make_scored("1", title="A", score=80.0).to_dict(),
                        make_scored("2", title="B", score=60.0).to_dict()]),
            encoding="utf-8",
        )
        spec = importlib.util.spec_from_file_location(
            "review_web",
            Path(__file__).resolve().parent.parent / "scripts" / "tools" / "review_web.py",
        )
        self.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.mod)
        self.server = self.mod.create_server(0, self.feedback, self.scored)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()
        self.tmp.cleanup()

    def _get(self, path: str) -> dict:
        with urllib.request.urlopen(self.base + path, timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _post_rate(self, uid: str, rating: str, reason: str = "") -> dict:
        req = urllib.request.Request(
            self.base + "/api/rate",
            data=json.dumps({"uid": uid, "rating": rating, "reason": reason}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def test_offers_endpoint(self) -> None:
        data = self._get("/api/offers")
        self.assertEqual(data["total"], 2)
        self.assertEqual(data["reviewed"], 0)
        self.assertEqual(data["offers"][0]["title"], "A")
        self.assertIsNone(data["offers"][0]["rating"])

    def test_rate_endpoint_roundtrip(self) -> None:
        result = self._post_rate("test:1", "yes", "strong match")
        self.assertTrue(result["ok"])
        self.assertEqual(result["reviewed"], 1)
        self.assertEqual(result["stats"]["yes"], 1)
        data = self._get("/api/offers")
        self.assertEqual(data["reviewed"], 1)
        rated = next(o for o in data["offers"] if o["uid"] == "test:1")
        self.assertEqual(rated["rating"], "yes")
        self.assertEqual(rated["reason"], "strong match")

    def test_version_endpoint(self) -> None:
        data = self._get("/api/version")
        self.assertIn("version", data)
        self.assertIn("commit", data)
        self.assertIn("branch", data)

    def test_rate_unknown_offer_rejected(self) -> None:
        req = urllib.request.Request(
            self.base + "/api/rate",
            data=json.dumps({"uid": "nope:9", "rating": "yes"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(ctx.exception.code, 400)


if __name__ == "__main__":
    unittest.main()

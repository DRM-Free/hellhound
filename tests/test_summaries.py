"""Unit tests for LLM offer summaries (feature #6)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import summaries
from schema import RawJob, ScoredJob

SAMPLE_JSON = (
    '{"field": "crypto", "required_skills": ["python", "pytorch"], '
    '"activities": "Build ML models for fraud detection."}'
)


def make_job(uid: str) -> ScoredJob:
    return ScoredJob(
        raw=RawJob(
            source="test",
            external_id=uid,
            title="ML Engineer",
            company="Acme",
            location="Remote",
            url=f"https://example.com/{uid}",
            description="python pytorch machine learning",
        ),
        score=50.0,
        tier="medium",
    )


class SummariesTestCase(unittest.TestCase):
    def test_parse_summary(self) -> None:
        parsed = summaries.parse_summary(f"Here you go: {SAMPLE_JSON}")
        self.assertEqual(parsed["field"], "crypto")
        self.assertEqual(parsed["required_skills"], ["python", "pytorch"])
        self.assertIn("fraud detection", parsed["activities"])
        self.assertIsNone(summaries.parse_summary(None))
        self.assertIsNone(summaries.parse_summary("no json here"))
        self.assertIsNone(summaries.parse_summary('{"field": "x", "required_skills": "nope"}'))

    def test_get_summary_caches_and_uses_cache(self) -> None:
        calls = {"n": 0}
        real_chat = summaries.chat

        def fake_chat(messages, model=None, cfg=None, temperature=0.1):
            calls["n"] += 1
            return SAMPLE_JSON

        summaries.chat = fake_chat
        with tempfile.TemporaryDirectory() as tmp:
            cache_path = Path(tmp) / "offer_summaries.json"
            job = make_job("1")
            first = summaries.get_summary(job, cache_path=cache_path)
            self.assertEqual(first["field"], "crypto")
            second = summaries.get_summary(job, cache_path=cache_path)
            self.assertEqual(second, first)
            self.assertEqual(calls["n"], 1)  # LLM called once, second served from cache
            self.assertTrue(cache_path.exists())
        summaries.chat = real_chat

    def test_get_summary_llm_unavailable(self) -> None:
        real_chat = summaries.chat
        summaries.chat = lambda *a, **k: None
        with tempfile.TemporaryDirectory() as tmp:
            result = summaries.get_summary(make_job("2"), cache_path=Path(tmp) / "s.json")
            self.assertIsNone(result)
        summaries.chat = real_chat


if __name__ == "__main__":
    unittest.main()

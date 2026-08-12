"""Unit tests for LLM offer summaries (feature #6)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import summaries
from schema import RawJob, ScoredJob

SAMPLE_JSON = (
    '{"field": "crypto", "required_skills": ["python", "pytorch"], '
    '"activities": "Build ML models for fraud detection.", "experience": "3-5 years"}'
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
        self.assertEqual(parsed["experience"], "3-5 years")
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


class PrewarmTestCase(unittest.TestCase):
    def test_pending_and_prewarm(self) -> None:
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "prewarm",
            Path(__file__).resolve().parent.parent / "scripts" / "tools" / "prewarm_summaries.py",
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        # Monkeypatch the module's data sources with temp files.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scored = root / "scored_jobs.json"
            scored.write_text(
                json.dumps(
                    [
                        make_job("a").to_dict(),
                        make_job("b").to_dict(),
                        make_job("c").to_dict(),
                    ]
                ),
                encoding="utf-8",
            )
            cache_path = root / "offer_summaries.json"
            cache_path.write_text(
                json.dumps({"test:b": {"field": "cached", "required_skills": [], "activities": "", "experience": ""}}),
                encoding="utf-8",
            )
            mod.load_offers = lambda: [make_job(x) for x in ("a", "b", "c")]
            mod.load_cache = lambda: {"test:b": {"field": "cached"}}

            real_chat = summaries.chat
            summaries.chat = lambda *a, **k: SAMPLE_JSON
            try:
                pending = mod._pending_offers(0)
                uids = [j.raw.uid for j in pending]
                self.assertEqual(uids, ["test:a", "test:c"])  # b already cached
                calls = {"n": 0}

                def fake_get_summary(job, model=None, ledger_path=None):
                    calls["n"] += 1
                    return {"field": "crypto", "required_skills": ["python"], "activities": "x", "experience": "3-5"}

                mod.get_summary = fake_get_summary
                mod.available = lambda: "test-model"
                self.assertEqual(mod.main(["--limit", "1"]), 0)
                self.assertEqual(calls["n"], 1)
            finally:
                summaries.chat = real_chat


if __name__ == "__main__":
    unittest.main()

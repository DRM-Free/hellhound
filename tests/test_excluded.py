"""Unit tests for the excluded-offers LLM review tool."""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
sys_path = __import__("sys")
sys_path.path.insert(0, str(SRC))

from schema import RawJob, ScoredJob

TOOL = Path(__file__).resolve().parent.parent / "scripts" / "tools" / "review_excluded.py"


def _load_tool():
    spec = importlib.util.spec_from_file_location("review_excluded", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _excluded_job(external_id: str, verdict: str = "excluded") -> ScoredJob:
    return ScoredJob(
        raw=RawJob(
            source="test",
            external_id=external_id,
            title="ML Engineer",
            company="Acme",
            location="US Only",
            url=f"https://example.com/{external_id}",
            description="pytorch machine learning medical imaging",
            posted_at="2026-08-10T00:00:00+00:00",
        ),
        score=40.0,
        tier="low",
        location_verdict=verdict,
        keep=False,
    )


class ReviewExcludedTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.mod = _load_tool()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_load_excluded(self) -> None:
        kept = _excluded_job("kept")
        kept.keep = True
        scored = self.root / "scored_jobs.json"
        scored.write_text(
            json.dumps([_excluded_job("bad").to_dict(), kept.to_dict()]),
            encoding="utf-8",
        )
        excluded = self.mod.load_excluded(scored)
        self.assertEqual([j.raw.external_id for j in excluded], ["bad"])

    def test_build_messages_injects_prompt_and_offers(self) -> None:
        messages = self.mod.build_messages([_excluded_job("1")], {"skills": ["pytorch"]})
        self.assertEqual(len(messages), 2)
        self.assertIn("Excluded Offers Review", messages[0]["content"])
        self.assertIn("excluded_offers", messages[1]["content"])
        self.assertIn("test:1", messages[1]["content"])

    def test_parse_findings(self) -> None:
        text = 'Here is the result: {"findings": [{"uid": "test:1", "verdict": "KEEP", "reason": "r"}]}'
        findings = self.mod.parse_findings(text)
        self.assertEqual(findings[0]["verdict"], "KEEP")
        self.assertEqual(self.mod.parse_findings("garbage"), [])
        self.assertEqual(self.mod.parse_findings(None), [])

    def test_render_report_groups_by_verdict(self) -> None:
        findings = [
            {"uid": "a", "verdict": "KEEP", "reason": "looks relevant"},
            {"uid": "b", "verdict": "UNCERTAIN", "reason": "unclear"},
            {"uid": "c", "verdict": "DROP", "reason": "fine to drop"},
        ]
        report = self.mod.render_report(findings, "2026-08-12T00:00:00", 3)
        self.assertIn("## KEEP (1)", report)
        self.assertIn("## UNCERTAIN (1)", report)
        self.assertIn("**a** — looks relevant", report)
        self.assertIn("Excluded offers reviewed: 3", report)


if __name__ == "__main__":
    unittest.main()

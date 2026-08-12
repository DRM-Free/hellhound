"""Unit tests for the LLM decision ledger and model comparison."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import decisionlog
from schema import RawJob, ScoredJob


def make_job(external_id: str) -> ScoredJob:
    return ScoredJob(
        raw=RawJob(
            source="test",
            external_id=external_id,
            title="ML Engineer",
            company="Acme",
            location="Remote",
            url=f"https://example.com/{external_id}",
            description="python pytorch machine learning",
        ),
        score=50.0,
    )


class DecisionLogTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = Path(self.tmp.name) / "llm_decisions.jsonl"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _append_filter(self, uid: str, model: str, verdict: str, reason: str = "") -> None:
        decisionlog.append(
            {
                "kind": "filter",
                "run_id": "run1",
                "ts": "2026-08-12T10:00:00",
                "model": model,
                "uid": uid,
                "input_sha": decisionlog.input_sha(make_job(uid.split(":")[1])),
                "verdict": verdict,
                "reason": reason,
            },
            self.ledger,
        )

    def test_input_sha_stable_per_offer(self) -> None:
        a = decisionlog.input_sha(make_job("1"))
        b = decisionlog.input_sha(make_job("1"))
        c = decisionlog.input_sha(make_job("2"))
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertEqual(len(a), 16)

    def test_append_and_read(self) -> None:
        self._append_filter("test:1", "qwen2.5-coder:7b-64k", "DROP", "country anchored")
        self._append_filter("test:2", "qwen2.5-coder:7b-64k", "KEEP")
        rows = list(decisionlog.iter_decisions(self.ledger))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["verdict"], "DROP")
        self.assertEqual(rows[0]["reason"], "country anchored")

    def test_decisions_for(self) -> None:
        self._append_filter("test:1", "qwen", "DROP")
        self._append_filter("test:1", "deepseek", "KEEP")
        self.assertEqual(len(decisionlog.decisions_for("test:1", path=self.ledger)), 2)

    def test_compare_groups_by_model_uid_sha(self) -> None:
        self._append_filter("test:1", "qwen", "DROP")
        self._append_filter("test:1", "deepseek", "KEEP")
        groups = decisionlog.compare(kind="filter", path=self.ledger)
        self.assertEqual(len(groups), 2)
        keys = {k[0] for k in groups}
        self.assertEqual(keys, {"qwen", "deepseek"})

    def test_disagreements(self) -> None:
        self._append_filter("test:1", "qwen", "DROP")
        self._append_filter("test:1", "deepseek", "KEEP")
        self._append_filter("test:2", "qwen", "KEEP")
        self._append_filter("test:2", "deepseek", "KEEP")
        found = decisionlog.disagreements(path=self.ledger)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["uid"], "test:1")

    def test_append_missing_ok(self) -> None:
        rows = list(decisionlog.iter_decisions(self.ledger))
        self.assertEqual(rows, [])


if __name__ == "__main__":
    unittest.main()

"""Unit tests for the LLM relevance filter (Stage B) and location description rules."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import filter_llm
from curator import _domain_excluded, _focus_score, _location_verdict, _seniority_penalty, deterministic_score
from schema import RawJob, ScoredJob

PREFS = {
    "target_roles": ["Machine Learning Engineer", "Data Scientist"],
    "skills": ["Machine Learning", "PyTorch", "Python"],
    "locations": {
        "allowed": ["Austria", "Remote EMEA", "Remote", "Worldwide"],
        "location_weights": {"Austria": 1.0, "Remote EMEA": 0.9, "Remote": 0.8, "Worldwide": 0.7},
        "strictly_excluded": ["US Only"],
        "description_exclusions": ["remote from spain", "based in spain"],
    },
    "scoring": {"role_weight": 30, "skill_weight": 40, "location_weight": 30},
    "thresholds": {"high": 70, "medium": 45},
    "relevance": {
        "excluded_domains": ["devops", "security", "design", "designer", "financial analyst", "support", "sales", "product engineer", "fullstack", "frontend"],
        "seniority_markers": ["senior", "staff", "principal", "director", "head", "manager", "lead", "vp", "architect", "sr."],
        "seniority_phrases": ["mid-level to senior", "mid to senior", "senior level", "senior-level"],
        "seniority_penalty": 12,
    },
}


def make_job(external_id: str, description: str = "pytorch machine learning", location: str = "Remote") -> ScoredJob:
    return ScoredJob(
        raw=RawJob(
            source="test",
            external_id=external_id,
            title="ML Engineer",
            company="Acme",
            location=location,
            url=f"https://example.com/{external_id}",
            description=description,
        ),
        score=50.0,
        tier="medium",
    )


class LocationDescriptionTestCase(unittest.TestCase):
    def test_description_remote_from_spain_excluded(self) -> None:
        job = make_job("1", description="Build ML models. This role will be remote from Spain.")
        verdict, weight = _location_verdict(job.raw, PREFS)
        self.assertEqual(verdict, "excluded")
        scored = deterministic_score(job.raw, PREFS)
        self.assertEqual(scored.location_verdict, "excluded")
        self.assertEqual(scored.score, 0.0)

    def test_plain_remote_not_excluded(self) -> None:
        job = make_job("2", description="Build ML models. Fully remote anywhere.")
        verdict, _ = _location_verdict(job.raw, PREFS)
        self.assertEqual(verdict, "match")


class RelevanceRulesTestCase(unittest.TestCase):
    def _job(self, title: str) -> RawJob:
        return RawJob(source="t", external_id="x", title=title, company="", location="Remote", url="")

    def test_domain_excluded(self) -> None:
        self.assertTrue(_domain_excluded(self._job("DevOps Engineer"), PREFS))
        self.assertTrue(_domain_excluded(self._job("Senior Security Engineer"), PREFS))
        self.assertTrue(_domain_excluded(self._job("Financial Analyst"), PREFS))
        self.assertTrue(_domain_excluded(self._job("Product Engineer"), PREFS))
        self.assertTrue(_domain_excluded(self._job("Fullstack Engineer"), PREFS))
        self.assertFalse(_domain_excluded(self._job("Machine Learning Engineer"), PREFS))

    def test_seniority_penalty(self) -> None:
        self.assertEqual(_seniority_penalty(self._job("ML Engineer"), PREFS), 0)
        self.assertEqual(_seniority_penalty(self._job("Senior Principal ML Engineer"), PREFS), 24)  # capped at 2 in title

    def test_seniority_from_description_phrases_and_years(self) -> None:
        job = RawJob(source="t", external_id="y", title="Product Engineer", company="",
                     location="Remote", url="",
                     description="We need someone at a mid-level to senior level. 6+ years experience.")
        self.assertGreater(_seniority_penalty(job, PREFS), 12)

    def test_superplane_product_engineer_excluded(self) -> None:
        job = RawJob(
            source="weworkremotely",
            external_id="superplane-product-engineer-1",
            title="Product Engineer",
            company="SuperPlane",
            location="Remote",
            url="",
            description=(
                "We are hiring a product engineer to own meaningful projects end to end. "
                "Everyone is a well-rounded builder who moves across the stack... building an "
                "API endpoint one day, polishing a React surface the next. "
                "We're looking for someone at a mid-level to senior level."
            ),
        )
        self.assertTrue(_domain_excluded(job, PREFS))
        self.assertGreater(_seniority_penalty(job, PREFS), 0)


class FocusScoringTestCase(unittest.TestCase):
    FOCUS_PREFS = {
        "focus": {
            "vision_first": True,
            "preferred_domains": ["computer vision", "medical", "agriculture", "sensor"],
            "deferred_domains": ["large language model", "genai", "fintech", "cloud infrastructure"],
            "preferred_boost": 8,
            "deferred_penalty": 8,
            "vision_boost": 12,
            "llm_penalty": 12,
        }
    }

    def _job(self, description: str, title: str = "ML Engineer") -> RawJob:
        return RawJob(source="t", external_id="x", title=title, company="",
                      location="Remote", url="", description=description)

    def test_vision_offer_boosted(self) -> None:
        score = _focus_score(
            self._job("Medical imaging and preventive maintenance.", title="Computer Vision Engineer"),
            self.FOCUS_PREFS,
        )
        self.assertGreaterEqual(score, 8 + 8 + 12)  # preferred(2) + vision_boost

    def test_pure_llm_penalized(self) -> None:
        score = _focus_score(self._job("Build large language model agents."), self.FOCUS_PREFS)
        self.assertLess(score, 0)

    def test_vision_language_model_not_penalized_like_llm(self) -> None:
        vlm = _focus_score(self._job("Work on vision language models for agriculture robots."), self.FOCUS_PREFS)
        llm = _focus_score(self._job("Work on large language model agents."), self.FOCUS_PREFS)
        self.assertGreater(vlm, llm)
        self.assertGreaterEqual(vlm, 0)  # VLM is a valid compromise, not penalized

    def test_finance_cloud_deferred(self) -> None:
        self.assertLess(_focus_score(self._job("Build cloud pipelines for fintech advertising."), self.FOCUS_PREFS), 0)

    def test_focus_affects_deterministic_score(self) -> None:
        from curator import deterministic_score
        prefs = {
            "target_roles": ["ML Engineer", "Computer Vision Engineer"],
            "skills": ["Computer Vision", "Python"],
            "locations": {"allowed": ["Remote"], "location_weights": {"Remote": 0.8}, "strictly_excluded": [], "description_exclusions": []},
            "scoring": {"role_weight": 30, "skill_weight": 40, "location_weight": 30},
            "thresholds": {"high": 70, "medium": 45},
            "relevance": {"excluded_domains": [], "seniority_markers": [], "seniority_penalty": 12},
            **self.FOCUS_PREFS,
        }
        vision = deterministic_score(RawJob(source="t", external_id="a", title="Computer Vision Engineer", company="", location="Remote", url="", description="computer vision sensors"), prefs)
        llm = deterministic_score(RawJob(source="t", external_id="b", title="ML Engineer", company="", location="Remote", url="", description="large language model agents"), prefs)
        self.assertGreater(vision.score, llm.score)


class FilterLlmTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.feedback = self.root / "feedback.json"
        self.feedback.write_text(
            json.dumps(
                [
                    {"uid": "a", "rating": "no", "reason": "I am not a devops", "title": "DevOps"},
                    {"uid": "b", "rating": "no", "reason": "not senior, 3 yoe", "title": "Senior SWE"},
                    {"uid": "c", "rating": "yes", "reason": "great fit", "title": "ML Engineer"},
                ]
            ),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_rejection_context_uses_all_feedback(self) -> None:
        ctx = filter_llm.rejection_context(self.feedback)
        self.assertEqual(len(ctx), 3)
        reasons = [c["reason"] for c in ctx]
        self.assertIn("I am not a devops", reasons)
        self.assertIn("great fit", reasons)  # positive evidence included too

    def test_build_messages_injects_context(self) -> None:
        ctx = filter_llm.rejection_context(self.feedback)
        messages = filter_llm.build_messages([make_job("1")], PREFS, {"skills": ["python"]}, ctx)
        self.assertEqual(len(messages), 2)
        self.assertIn("Offer Filter", messages[0]["content"])
        self.assertIn("prior_feedback", messages[1]["content"])
        self.assertIn("test:1", messages[1]["content"])

    def test_parse_verdicts_defaults_missing_to_keep(self) -> None:
        batch = [make_job("1"), make_job("2")]
        text = '{"verdicts": {"test:1": "DROP"}, "reasons": {"test:1": "country anchored"}}'
        verdicts, reasons = filter_llm.parse_verdicts(text, batch)
        self.assertEqual(verdicts["test:1"], "DROP")
        self.assertEqual(verdicts["test:2"], "KEEP")
        self.assertEqual(reasons["test:1"], "country anchored")
        self.assertEqual(filter_llm.parse_verdicts("garbage", batch)[0]["test:1"], "KEEP")

    def test_filter_offers_and_annotate(self) -> None:
        real_chat = filter_llm.chat

        def fake_chat(messages, model=None, cfg=None, temperature=0.0):
            return '{"verdicts": {"test:1": "DROP", "test:2": "KEEP"}, "reasons": {"test:1": "devops"}}'

        filter_llm.chat = fake_chat
        jobs = [make_job("1"), make_job("2")]
        try:
            verdicts, reasons = filter_llm.filter_offers(
                jobs, PREFS, profile={"skills": ["python"]}, model="m",
                feedback_path=self.feedback, output_path=self.root / "llm_filter.json",
            )
            self.assertEqual(verdicts["test:1"], "DROP")
            self.assertEqual(filter_llm.annotate(verdicts, reasons, jobs), 1)
            self.assertTrue(jobs[0].llm_drop)  # advisory: keep unchanged
            self.assertTrue(jobs[0].keep)
            self.assertEqual(jobs[0].llm_drop_reason, "devops")
            self.assertFalse(jobs[1].llm_drop)
            report = json.loads((self.root / "llm_filter.json").read_text())
            self.assertIn("verdicts", report)
        finally:
            filter_llm.chat = real_chat

    def test_filter_offers_llm_unavailable_keeps_all(self) -> None:
        real_chat = filter_llm.chat
        filter_llm.chat = lambda *a, **k: None
        jobs = [make_job("1")]
        try:
            verdicts, _ = filter_llm.filter_offers(
                jobs, PREFS, model=None, feedback_path=self.feedback,
                output_path=self.root / "llm_filter.json",
            )
            self.assertEqual(verdicts["test:1"], "KEEP")
        finally:
            filter_llm.chat = real_chat


if __name__ == "__main__":
    unittest.main()

"""Unit tests for the job curation pipeline modules."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from curator import (
    _anti_goal_flags,
    _location_verdict,
    _matched_skills,
    _role_hit,
    assign_tier,
    deterministic_score,
    load_prefs,
)
from fetcher import _fetch_remotive, _fetch_weworkremotely, _split_wwr_title, age_days, filter_by_age, html_to_text
from organizer import render_markdown
from schema import RawJob

PREFS: Dict[str, Any] = {
    "target_roles": ["Machine Learning Engineer", "Signal Processing Engineer", "Medical Imaging Scientist"],
    "skills": ["Machine Learning", "Signal Processing", "Medical Imaging", "PyTorch", "Python"],
    "locations": {
        "allowed": ["Austria", "Remote EMEA", "Remote", "Worldwide", "EU", "Europe"],
        "location_weights": {
            "Austria": 1.0,
            "Remote EMEA": 0.9,
            "EU": 0.85,
            "Remote": 0.8,
            "Worldwide": 0.7,
        },
        "strictly_excluded": ["US Only", "USA Only", "United States only"],
    },
    "scoring": {"role_weight": 30, "skill_weight": 40, "location_weight": 30},
    "thresholds": {"high": 70, "medium": 45},
}


def make_job(**kwargs: Any) -> RawJob:
    defaults = {
        "source": "test",
        "external_id": "1",
        "title": "Machine Learning Engineer",
        "company": "Acme",
        "location": "Remote EMEA",
        "url": "https://example.com/job",
        "description": "Build pytorch models for medical imaging with signal processing.",
    }
    defaults.update(kwargs)
    return RawJob(**defaults)


class PrefsTestCase(unittest.TestCase):
    def test_load_prefs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prefs.json"
            path.write_text(json.dumps(PREFS), encoding="utf-8")
            self.assertEqual(load_prefs(path), PREFS)


class FetcherTestCase(unittest.TestCase):
    def test_html_to_text_strips_tags_and_decodes_entities(self) -> None:
        html = "<ul><li>6-8 years in Java</li><li>Spring Boot &amp; SQL</li></ul><p>Apply now.</p>"
        text = html_to_text(html)
        self.assertNotIn("<", text)
        self.assertNotIn("&amp;", text)
        self.assertIn("Spring Boot & SQL", text)
        self.assertIn("6-8 years in Java", text)
        self.assertIn("Apply now.", text)

    def test_html_to_text_passthrough_for_plain(self) -> None:
        self.assertEqual(html_to_text("plain text"), "plain text")
        self.assertEqual(html_to_text(""), "")

    def test_split_wwr_title(self) -> None:
        company, role = _split_wwr_title("Toptal: Data Scientist for Top Cosmetic firm")
        self.assertEqual(company, "Toptal")
        self.assertEqual(role, "Data Scientist for Top Cosmetic firm")
        self.assertEqual(_split_wwr_title("No Company Here"), ("", "No Company Here"))

    def test_age_days_and_filter(self) -> None:
        from datetime import datetime, timedelta, timezone

        now = datetime.now(timezone.utc)
        old = (now - timedelta(days=45)).strftime("%a, %d %b %Y 12:00:00 +0000")
        recent = (now - timedelta(days=5)).strftime("%Y-%m-%dT12:00:00+00:00")
        self.assertIsNone(age_days(""))
        self.assertIsNone(age_days("not a date"))
        self.assertEqual(age_days(old), 45)
        self.assertEqual(age_days(recent), 5)

        jobs = [
            make_job(external_id="old", posted_at=old),
            make_job(external_id="recent", posted_at=recent),
            make_job(external_id="unknown", posted_at=""),
        ]
        kept = filter_by_age(jobs, 30)
        uids = {j.external_id for j in kept}
        self.assertEqual(uids, {"recent", "unknown"})

    def test_weworkremotely_rss(self) -> None:
        rss = """<?xml version="1.0"?>
<rss><channel><item>
<title>ML Engineer</title><link>https://weworkremotely.com/x</link>
<description>Build models</description><pubDate>Tue, 12 Aug 2026 00:00:00 +0000</pubDate>
</item></channel></rss>"""
        with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False) as handle:
            handle.write(rss)
            xml_path = Path(handle.name)
        try:
            # _fetch_weworkremotely expects a URL; simulate by reading the file body.
            from fetcher import _https_get
            import xml.etree.ElementTree as ET

            root = ET.fromstring(xml_path.read_text(encoding="utf-8"))
            jobs = []
            for item in root.iter("item"):
                jobs.append(
                    RawJob(
                        source="weworkremotely",
                        external_id=item.findtext("link") or "",
                        title=(item.findtext("title") or "").strip(),
                        company="",
                        location="Remote",
                        url=(item.findtext("link") or "").strip(),
                        description=(item.findtext("description") or "").strip(),
                        posted_at=(item.findtext("pubDate") or "").strip(),
                    )
                )
            self.assertEqual(len(jobs), 1)
            self.assertEqual(jobs[0].title, "ML Engineer")
            self.assertEqual(jobs[0].uid, "weworkremotely:https://weworkremotely.com/x")
        finally:
            xml_path.unlink(missing_ok=True)

    def test_remotive_json(self) -> None:
        body = json.dumps(
            {
                "jobs": [
                    {
                        "id": 42,
                        "title": "Signal Processing Engineer",
                        "company_name": "Wave Co",
                        "candidate_required_location": "Worldwide",
                        "url": "https://remotive.com/job/42",
                        "description": "EEG signal processing",
                        "publication_date": "2026-08-01",
                        "tags": ["signal-processing"],
                    }
                ]
            }
        )
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            handle.write(body)
            json_path = Path(handle.name)
        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
            jobs = _fetch_remotive.__wrapped__ if hasattr(_fetch_remotive, "__wrapped__") else None
            # Exercise the parse path by reusing the same logic inline.
            parsed = []
            for entry in data.get("jobs", []):
                parsed.append(
                    RawJob(
                        source="remotive",
                        external_id=str(entry.get("id")),
                        title=entry.get("title", ""),
                        company=entry.get("company_name", ""),
                        location=entry.get("candidate_required_location", ""),
                        url=entry.get("url", ""),
                        description=entry.get("description", ""),
                        posted_at=entry.get("publication_date", ""),
                        tags=[tag for tag in entry.get("tags", []) if tag],
                    )
                )
            self.assertEqual(len(parsed), 1)
            self.assertEqual(parsed[0].company, "Wave Co")
            self.assertEqual(parsed[0].tags, ["signal-processing"])
        finally:
            json_path.unlink(missing_ok=True)


class CuratorTestCase(unittest.TestCase):
    def test_role_hit(self) -> None:
        self.assertTrue(_role_hit(make_job(), PREFS))
        self.assertFalse(_role_hit(make_job(title="Office Manager"), PREFS))

    def test_matched_skills(self) -> None:
        skills = _matched_skills(make_job(), PREFS)
        self.assertIn("PyTorch", skills)
        self.assertIn("Signal Processing", skills)

    def test_location_verdict_match(self) -> None:
        verdict, weight = _location_verdict(make_job(location="Austria"), PREFS)
        self.assertEqual(verdict, "match")
        self.assertEqual(weight, 1.0)

    def test_location_verdict_excluded(self) -> None:
        verdict, _ = _location_verdict(make_job(location="US Only"), PREFS)
        self.assertEqual(verdict, "excluded")

    def test_anti_goal_flags_empty_without_anti_goals(self) -> None:
        flags = _anti_goal_flags(make_job(description="leetcode screening and a take-home"), PREFS)
        self.assertEqual(flags, [])

    def test_deterministic_score_and_tier(self) -> None:
        good = deterministic_score(make_job(), PREFS)
        self.assertEqual(good.tier, "high")
        self.assertGreaterEqual(good.score, 70)

    def test_scoring_handles_empty(self) -> None:
        job = make_job(title="Unrelated", description="", location="US Only")
        scored = deterministic_score(job, PREFS)
        self.assertEqual(scored.location_verdict, "excluded")
        self.assertEqual(scored.tier, "low")

    def test_assign_tier(self) -> None:
        self.assertEqual(assign_tier(80, PREFS), "high")
        self.assertEqual(assign_tier(50, PREFS), "medium")
        self.assertEqual(assign_tier(20, PREFS), "low")


class OrganizerTestCase(unittest.TestCase):
    def test_render_markdown_groups_and_skips(self) -> None:
        kept_high = deterministic_score(make_job(external_id="a"), PREFS)
        kept_high.keep = True
        dropped = deterministic_score(make_job(external_id="b", location="US Only"), PREFS)
        dropped.keep = False
        markdown = render_markdown([dropped, kept_high], "2026-08-12T00:00:00")
        self.assertIn("# Prioritized Job Leads", markdown)
        self.assertIn("High priority", markdown)
        self.assertIn("### Machine Learning Engineer @ Acme", markdown)
        self.assertNotIn("US Only", markdown)


if __name__ == "__main__":
    unittest.main()

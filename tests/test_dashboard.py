"""Unit tests for the status/heartbeat helpers and the dashboard stage."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from dashboard import (
    load_needs_input,
    mark_needs_input_done,
    overall_status,
    render_dashboard,
    snapshot_path,
    write_dashboard_snapshot,
)
from status import git_info, load_state, record_stage


class StatusTestCase(unittest.TestCase):
    def test_record_and_load_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pipeline_state.json"
            record_stage("fetcher", {"stage": "fetcher", "status": "ok", "total_jobs": 5}, path)
            record_stage("curator", {"stage": "curator", "status": "ok", "kept": 3}, path)
            state = load_state(path)
            self.assertEqual(state["fetcher"]["status"], "ok")
            self.assertEqual(state["curator"]["kept"], 3)
            self.assertEqual(len(state), 2)

    def test_load_state_missing_and_corrupt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(load_state(Path(tmp) / "nope.json"), {})
            bad = Path(tmp) / "bad.json"
            bad.write_text("{not json", encoding="utf-8")
            self.assertEqual(load_state(bad), {})

    def test_git_info_reports_commit_in_repo(self) -> None:
        info = git_info()
        self.assertIn("commit", info)
        self.assertTrue(len(info["commit"]) > 0)


class DashboardTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.state_path = self.root / "pipeline_state.json"
        self.needs_path = self.root / "needs_input.json"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _write_state(self) -> None:
        record_stage("fetcher", {"stage": "fetcher", "status": "partial", "total_jobs": 9,
                                 "finished": "2026-08-12T10:00:00", "duration_seconds": 1.2,
                                 "platforms": {"weworkremotely": {"status": "ok", "jobs": 5, "error": ""},
                                               "remotive": {"status": "error", "jobs": 0, "error": "404"}}}, self.state_path)
        record_stage("curator", {"stage": "curator", "status": "ok", "kept": 4,
                                 "finished": "2026-08-12T10:00:02", "duration_seconds": 0.4}, self.state_path)
        record_stage("organizer", {"stage": "organizer", "status": "ok", "leads": 4,
                                   "finished": "2026-08-12T10:00:03", "duration_seconds": 0.1}, self.state_path)

    def test_overall_status(self) -> None:
        self.assertEqual(overall_status({}), "no runs yet")
        self._write_state()
        self.assertEqual(overall_status(load_state(self.state_path)), "partial")

    def test_render_dashboard_sections(self) -> None:
        self._write_state()
        self.needs_path.write_text(
            '[{"id": "tune-thresholds", "title": "Tune thresholds", "notes": "Review leads.", "done": false}]',
            encoding="utf-8",
        )
        markdown = render_dashboard(
            load_state(self.state_path), "9.9.9", "2026-08-12T00:00:00", needs_path=self.needs_path
        )
        self.assertIn("# Job Curator Dashboard", markdown)
        self.assertIn("**Version:** 9.9.9", markdown)
        self.assertIn("## Platform Health", markdown)
        self.assertIn("| weworkremotely | ok | 5 | — |", markdown)
        self.assertIn("## Needs Input", markdown)
        self.assertIn("**tune-thresholds** Tune thresholds", markdown)
        self.assertIn("## Pipeline Stages", markdown)

    def test_render_dashboard_empty(self) -> None:
        self.needs_path.write_text("[]", encoding="utf-8")
        markdown = render_dashboard({}, "0.0.0", "2026-08-12T00:00:00", needs_path=self.needs_path)
        self.assertIn("Overall status:** no runs yet", markdown)
        self.assertIn("_No open items", markdown)

    def test_render_dashboard_shows_build_commit(self) -> None:
        self.needs_path.write_text("[]", encoding="utf-8")
        record_stage("fetcher", {"stage": "fetcher", "status": "ok", "total_jobs": 5,
                                 "commit": "abc1234", "branch": "main"}, self.state_path)
        markdown = render_dashboard(load_state(self.state_path), "0.0.0", "2026-08-12T00:00:00", needs_path=self.needs_path)
        self.assertIn("Version:** 0.0.0 (commit abc1234@main)", markdown)

    def test_mark_needs_input_done(self) -> None:
        self.needs_path.write_text(
            '[{"id": "tune-thresholds", "title": "x", "done": false}]',
            encoding="utf-8",
        )
        self.assertTrue(mark_needs_input_done("tune-thresholds", self.needs_path))
        payload = load_needs_input(self.needs_path)
        self.assertTrue(payload[0]["done"])
        self.assertFalse(mark_needs_input_done("missing-id", self.needs_path))

    def test_snapshot_path_and_write(self) -> None:
        from datetime import datetime

        when = datetime(2026, 8, 12, 16, 21, 20)
        expected = self.root / "dashboard" / "2026-08-12_162120.md"
        self.assertEqual(snapshot_path(when, history_dir=self.root / "dashboard"), expected)
        written = write_dashboard_snapshot("# test", when=when)
        self.assertTrue(written.exists())
        self.assertIn("2026-08-12_162120.md", written.name)


if __name__ == "__main__":
    unittest.main()

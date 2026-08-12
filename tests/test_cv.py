"""Unit tests for CV processing and curator prompt assembly."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import zlib
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from curator import build_prompt, deterministic_score, llm_analysis, llm_available, llm_settings
from cv import _minimal_pdf_text, _years_experience, derive_profile, extract_text
from schema import RawJob

PREFS = {
    "target_roles": ["Machine Learning Engineer", "Signal Processing Engineer"],
    "skills": ["Signal Processing", "PyTorch", "Python", "MRI"],
    "locations": {
        "allowed": ["Austria", "Remote"],
        "location_weights": {"Austria": 1.0, "Remote": 0.8},
        "strictly_excluded": ["US Only"],
    },
    "scoring": {"role_weight": 30, "skill_weight": 40, "location_weight": 30},
    "thresholds": {"high": 70, "medium": 45},
}


def make_pdf(text: str, compressed: bool = False) -> bytes:
    """Build a minimal single-stream PDF whose text is extracted by the fallback."""
    payload = f"BT /F1 12 Tf ({text}) Tj ET".encode()
    stream = zlib.compress(payload) if compressed else payload
    return (
        b"%PDF-1.7\n1 0 obj<</Type/Catalog>>endobj\n"
        b"2 0 obj<</Filter/FlateDecode>>stream\n" + stream + b"\nendstream\nendobj\n%%EOF"
    )


class CvTestCase(unittest.TestCase):
    def test_extract_text_missing_file(self) -> None:
        self.assertEqual(extract_text(Path("/nonexistent/cv.pdf")), "")

    def test_minimal_pdf_text_compressed(self) -> None:
        self.assertEqual(_minimal_pdf_text(make_pdf("signal processing", compressed=True)), "signal processing")

    def test_minimal_pdf_text_uncompressed(self) -> None:
        self.assertEqual(_minimal_pdf_text(make_pdf("python pytorch")), "python pytorch")

    def test_years_experience(self) -> None:
        self.assertEqual(_years_experience("over 5 years in ML and 8+ years total"), "8+")
        self.assertEqual(_years_experience("no numbers here"), "")

    def test_derive_profile(self) -> None:
        text = (
            "Signal Processing Engineer, Senior\n"
            "5+ years designing DSP pipelines in Python with PyTorch and MRI data.\n"
            "Master in Electrical Engineering."
        )
        profile = derive_profile(text, PREFS)
        self.assertIn("PyTorch", profile["skills"])
        self.assertIn("Python", profile["skills"])
        self.assertIn("Signal Processing Engineer", profile["role_hits"])
        self.assertEqual(profile["seniority"], "senior")
        self.assertEqual(profile["years_experience"], "5+")
        self.assertIn("master", profile["degrees"])

    def test_derive_profile_empty(self) -> None:
        profile = derive_profile("", PREFS)
        self.assertEqual(profile["skills"], [])
        self.assertEqual(profile["headline"], "")

    def test_load_profile_missing_cv(self) -> None:
        from cv import load_profile

        self.assertEqual(load_profile(cv_path=Path("/nonexistent/cv.pdf")), {})


class CuratorPromptTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.job = RawJob(
            source="test",
            external_id="1",
            title="Signal Processing Engineer",
            company="Acme",
            location="Austria",
            url="https://example.com",
            description="pytorch signal processing",
        )

    def test_build_prompt_without_profile(self) -> None:
        prompt = build_prompt(self.job, PREFS)
        self.assertIn("Candidate target roles", prompt)
        self.assertIn("Job title: Signal Processing Engineer", prompt)
        self.assertNotIn("CV-derived", prompt)

    def test_build_prompt_with_profile(self) -> None:
        profile = {"skills": ["pytorch"], "seniority": "senior", "years_experience": "5+"}
        prompt = build_prompt(self.job, PREFS, profile)
        self.assertIn("Candidate CV-derived profile", prompt)
        self.assertIn("pytorch", prompt)

    def test_profile_never_overrides_prefs_source(self) -> None:
        prompt = build_prompt(self.job, PREFS, {"skills": ["pytorch"]})
        self.assertIn(json.dumps(PREFS["target_roles"]), prompt)

    def test_deterministic_score_unaffected(self) -> None:
        scored = deterministic_score(self.job, PREFS)
        self.assertEqual(scored.tier, "high")

    def test_llm_settings_defaults_match_willhaben_stack(self) -> None:
        import os

        for var in ("LLM_API_BASE_URL", "LLM_API_KEY", "LLM_MODEL", "LLM_TIMEOUT"):
            os.environ.pop(var, None)
        settings = llm_settings()
        self.assertEqual(settings["model"], "qwen2.5-coder-14b")
        self.assertTrue(settings["api_base_url"].endswith("/v1"))
        self.assertEqual(settings["api_key"], "any-string")
        self.assertEqual(settings["timeout"], 60)

    def test_llm_unavailable_returns_none(self) -> None:
        settings = {"api_base_url": "http://127.0.0.1:1/v1", "api_key": "x", "model": "qwen2.5-coder-14b"}
        self.assertIsNone(llm_available(settings))

    def test_llm_analysis_via_chat_completions(self) -> None:
        captured = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                captured["body"] = json.loads(self.rfile.read(length).decode("utf-8"))
                payload = json.dumps(
                    {"choices": [{"message": {"content": '{"score": 87, "analysis": "Great fit"}'}}]}
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            settings = {
                "api_base_url": f"http://127.0.0.1:{server.server_port}/v1",
                "api_key": "any-string",
                "model": "qwen2.5-coder-14b",
                "timeout": 10,
            }
            analysis, score = llm_analysis(self.job, PREFS, settings["model"], settings=settings)
            self.assertEqual(score, 87.0)
            self.assertEqual(analysis, "Great fit")
            self.assertEqual(captured["body"]["model"], "qwen2.5-coder-14b")
            self.assertEqual(len(captured["body"]["messages"]), 2)
            self.assertEqual(captured["body"]["messages"][0]["role"], "system")
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    unittest.main()

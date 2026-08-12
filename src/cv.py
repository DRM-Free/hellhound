"""CV processing: extract text from the private CV and derive a targeting profile.

The derived profile is injected into the curator's LLM prompt so scoring and
analysis use the user's real background. PDF text extraction prefers the
`pdftotext` binary (poppler, available on Arch); if it is missing it degrades
to a minimal stdlib extractor, and if that also fails it returns an empty
profile — never a crash.

Privacy: raw CV text is never persisted or printed. Only derived fields
(skills, role hits, seniority, years, truncated headline) are written to the
transient artifact `output/cv_profile.json`.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import subprocess
import sys
import time
import zlib
from pathlib import Path
from typing import Any, Dict, List

from status import record_stage, setup_logging, stamp

REPO_ROOT = Path(__file__).resolve().parent.parent
CV_PATH = REPO_ROOT / "config" / "cv.pdf"
PREFS_PATH = REPO_ROOT / "config" / "user_prefs.json"
OUTPUT_DIR = REPO_ROOT / "output"
PROFILE_PATH = OUTPUT_DIR / "cv_profile.json"

PDFTOTEXT_CMD = "pdftotext"
PDFTOTEXT_TIMEOUT = 30
HEADLINE_MAX = 120

SENIORITY_TERMS = {
    "junior": "junior",
    "senior": "senior",
    "lead": "lead",
    "principal": "principal",
    "staff": "staff",
}
DEGREE_TERMS = ["phd", "doctorate", "master", "msc", "bsc", "bachelor"]


def extract_text(cv_path: Path = CV_PATH) -> str:
    """Extract text from a PDF using pdftotext, with stdlib fallback."""
    if not cv_path.exists():
        return ""
    try:
        result = subprocess.run(
            [PDFTOTEXT_CMD, str(cv_path), "-"],
            capture_output=True,
            text=True,
            timeout=PDFTOTEXT_TIMEOUT,
            check=False,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        return _minimal_pdf_text(cv_path.read_bytes())
    except OSError:
        return ""


def _minimal_pdf_text(raw: bytes) -> str:
    """Best-effort stdlib PDF text extraction from flate-compressed streams."""
    pieces: List[str] = []
    for stream in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw, re.DOTALL):
        data = stream.group(1)
        if data[:2] == b"\x78\x9c":
            try:
                data = zlib.decompress(data)
            except zlib.error:
                continue
        try:
            text = data.decode("latin-1", errors="replace")
        except (UnicodeDecodeError, ValueError):
            continue
        pieces.extend(
            group[0][1:-1] for group in re.finditer(r"\((?:[^()\\]|\\.)*\)", text)
        )
    return "\n".join(pieces)


def _years_experience(text: str) -> str:
    """Extract the largest 'N years' figure found in the CV text."""
    matches = [int(n) for n in re.findall(r"(\d{1,2})\s*\+?\s*years?", text.lower())]
    return f"{max(matches)}+" if matches else ""


def derive_profile(text: str, prefs: Dict[str, Any]) -> Dict[str, Any]:
    """Derive a lightweight targeting profile from extracted CV text."""
    lowered = text.lower()
    skill_keywords = prefs.get("skill_keywords", [])
    role_keywords = prefs.get("role_keywords", []) + [
        role.lower() for role in prefs.get("target_roles", [])
    ]
    skills = sorted({skill for skill in skill_keywords if skill.lower() in lowered})
    role_hits = sorted({role for role in role_keywords if role in lowered})

    seniority = ""
    for term, label in SENIORITY_TERMS.items():
        if re.search(rf"\b{term}\b", lowered):
            seniority = label
    degrees = [term for term in DEGREE_TERMS if term in lowered]

    first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
    return {
        "skills": skills,
        "role_hits": role_hits,
        "seniority": seniority,
        "years_experience": _years_experience(text),
        "degrees": degrees,
        "headline": first_line[:HEADLINE_MAX],
    }


def load_profile(
    cv_path: Path = CV_PATH,
    prefs: Dict[str, Any] | None = None,
    output_path: Path = PROFILE_PATH,
    logger: logging.Logger | None = None,
) -> Dict[str, Any]:
    """Extract text, derive the profile, persist it, and return the profile.

    Never raises: a missing/unparseable CV yields an empty profile.
    """
    logger = logger or logging.getLogger("cv")
    if prefs is None:
        with PREFS_PATH.open(encoding="utf-8") as handle:
            prefs = json.load(handle)
    if not cv_path.exists():
        logger.info("CV not found at %s; using empty profile", cv_path)
        return {}
    text = extract_text(cv_path)
    if not text:
        logger.warning("Could not extract text from %s; using empty profile", cv_path)
        return {}
    profile = derive_profile(text, prefs)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(profile, indent=2, ensure_ascii=False), encoding="utf-8")
    return profile


def parse_args(argv: List[str]) -> argparse.Namespace:
    """Parse command-line arguments for the CV processor."""
    parser = argparse.ArgumentParser(description="Extract a targeting profile from the CV.")
    parser.add_argument("--cv", type=Path, default=CV_PATH, help="Path to the CV PDF.")
    parser.add_argument("--output", type=Path, default=PROFILE_PATH, help="Profile artifact path.")
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable DEBUG logging.")
    return parser.parse_args(argv)


def main(argv: List[str] | None = None) -> int:
    """CLI entry point for the CV processor."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    logger = setup_logging("cv", args.verbose)
    started = time.monotonic()
    profile = load_profile(args.cv, output_path=args.output, logger=logger)
    if not profile:
        print("No profile derived (CV missing or unreadable).")
    else:
        print(
            "Derived CV profile: "
            f"{len(profile['skills'])} skills, {len(profile['role_hits'])} role hits, "
            f"seniority={profile['seniority'] or 'n/a'}, years={profile['years_experience'] or 'n/a'} "
            f"-> {args.output}"
        )
    record_stage(
        "cv",
        {
            "stage": "cv",
            "status": "ok" if profile else "empty",
            "started": stamp(),
            "finished": stamp(),
            "duration_seconds": round(time.monotonic() - started, 1),
            "skills": len(profile.get("skills", [])),
            "role_hits": len(profile.get("role_hits", [])),
        },
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

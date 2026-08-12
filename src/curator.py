"""Curator stage: analyze, score, and filter raw listings against user prefs.

Scoring is deterministic and rule-based. When a local Ollama instance is
available, its analysis enriches the score; when it is not, the curator
degrades gracefully and never fails the pipeline.

Preferences are loaded from config/user_prefs.json at runtime and are never
hardcoded in this module or in LLM prompts.

Artifact: output/scored_jobs.json
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import ssl
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from schema import RawJob, ScoredJob
from status import record_stage, setup_logging, stamp

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = REPO_ROOT / "config" / "user_prefs.json"
OUTPUT_DIR = REPO_ROOT / "output"
RAW_JOBS_PATH = OUTPUT_DIR / "raw_jobs.json"
SCORED_JOBS_PATH = OUTPUT_DIR / "scored_jobs.json"

OLLAMA_BASE = "http://localhost:11434"
OLLAMA_TIMEOUT = 60


def load_prefs(path: Path = CONFIG_PATH) -> Dict[str, Any]:
    """Load the private user preferences JSON."""
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def load_raw_jobs(path: Path = RAW_JOBS_PATH) -> List[RawJob]:
    """Load the fetcher artifact; returns empty list if missing or invalid."""
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    return [RawJob.from_dict(entry) for entry in payload]


def _text(job: RawJob) -> str:
    """Concatenate searchable text for a raw job."""
    return " ".join([job.title, job.company, job.location, job.description, " ".join(job.tags)])


def _matched_skills(job: RawJob, prefs: Dict[str, Any]) -> List[str]:
    """Return the user skill keywords present in a job's text."""
    haystack = _text(job).lower()
    skills = prefs.get("skill_keywords", [])
    return [skill for skill in skills if skill.lower() in haystack]


def _location_verdict(job: RawJob, prefs: Dict[str, Any]) -> Tuple[str, float]:
    """Classify location against allowed/excluded lists. Returns (verdict, weight)."""
    location = job.location.lower()
    excluded = prefs.get("locations", {}).get("strictly_excluded", [])
    if any(term.lower() in location for term in excluded):
        return ("excluded", 0.0)
    weights = prefs.get("locations", {}).get("location_weights", {})
    for term, weight in weights.items():
        if term.lower() in location:
            return ("match", weight)
    if not job.location.strip():
        return ("unknown", 0.5)
    return ("no-match", 0.0)


def _anti_goal_flags(job: RawJob, prefs: Dict[str, Any]) -> List[str]:
    """Flag anti-goal keyword hits in a job's text."""
    haystack = _text(job).lower()
    penalties = prefs.get("anti_goals", {}).get("penalty_keywords", [])
    return [term for term in penalties if term.lower() in haystack]


def _role_hit(job: RawJob, prefs: Dict[str, Any]) -> bool:
    """Return True if a target role or role keyword appears in the title."""
    title = job.title.lower()
    roles = [role.lower() for role in prefs.get("target_roles", [])]
    keywords = [kw.lower() for kw in prefs.get("role_keywords", [])]
    return any(role in title for role in roles) or any(kw in title for kw in keywords)


def deterministic_score(job: RawJob, prefs: Dict[str, Any]) -> ScoredJob:
    """Score a raw job using only deterministic rules."""
    weights = prefs.get("scoring", {})
    role_w = weights.get("role_weight", 30)
    skill_w = weights.get("skill_weight", 40)
    loc_w = weights.get("location_weight", 20)
    anti_w = weights.get("anti_goal_weight", 10)

    role_component = role_w if _role_hit(job, prefs) else 0.0

    skills = _matched_skills(job, prefs)
    skill_hits = min(len(skills), 5) / 5.0
    skill_component = skill_w * skill_hits

    location_verdict, location_weight = _location_verdict(job, prefs)
    location_component = loc_w * location_weight

    flags = _anti_goal_flags(job, prefs)
    penalty = prefs.get("anti_goals", {}).get("penalty_score", 20) * len(flags)
    anti_component = max(0.0, anti_w - min(penalty, anti_w * 2)) if flags else anti_w

    score = role_component + skill_component + location_component + anti_component
    score = round(max(0.0, min(100.0, score)), 1)

    return ScoredJob(
        raw=job,
        score=score,
        tier=assign_tier(score, prefs),
        matched_skills=skills,
        location_verdict=location_verdict,
        anti_goal_flags=flags,
    )


def ollama_available(base: str = OLLAMA_BASE) -> Optional[str]:
    """Return a usable model name from a local Ollama, or None if unavailable."""
    try:
        request = urllib.request.Request(f"{base}/api/tags")
        context = ssl.create_default_context()
        with urllib.request.urlopen(request, timeout=5, context=context) as response:
            payload = json.loads(response.read().decode("utf-8"))
        models = [m.get("name") for m in payload.get("models", [])]
        if not models:
            return None
        return models[0]
    except Exception:  # noqa: BLE001 - Ollama is optional
        return None


def build_prompt(
    job: RawJob,
    prefs: Dict[str, Any],
    profile: Optional[Dict[str, Any]] = None,
) -> str:
    """Assemble the LLM curation prompt from a job, preferences, and a CV profile."""
    lines = [
        "You curate job postings against a candidate profile. ",
        "Assess only the job described below. ",
        f"Candidate target roles: {json.dumps(prefs.get('target_roles', []))}. ",
        f"Candidate skills: {json.dumps(prefs.get('skills', []))}. ",
        f"Allowed locations: {json.dumps(prefs.get('locations', {}).get('allowed', []))}. ",
        f"Candidate anti-goals: {json.dumps(prefs.get('anti_goals', {}).get('penalty_keywords', []))}. ",
    ]
    if profile:
        lines.append(
            f"Candidate CV-derived profile: {json.dumps(profile, ensure_ascii=False)}. "
        )
    lines += [
        'Reply with ONLY a JSON object: {"score": <int 0-100>, "analysis": "<short sentence>"}.\n',
        f"Job title: {job.title}\n",
        f"Company: {job.company}\n",
        f"Location: {job.location}\n",
        f"Description: {job.description[:4000]}\n",
    ]
    return "".join(lines)


def llm_analysis(
    job: RawJob,
    prefs: Dict[str, Any],
    model: str,
    profile: Optional[Dict[str, Any]] = None,
) -> Optional[Tuple[str, float]]:
    """Ask the local LLM for an analysis and 0-100 fit score. Returns None on failure."""
    prompt = build_prompt(job, prefs, profile)
    payload = json.dumps({"model": model, "prompt": prompt, "stream": False}).encode("utf-8")
    request = urllib.request.Request(
        f"{OLLAMA_BASE}/api/generate", data=payload, headers={"Content-Type": "application/json"}
    )
    try:
        context = ssl.create_default_context()
        with urllib.request.urlopen(request, timeout=OLLAMA_TIMEOUT, context=context) as response:
            result = json.loads(response.read().decode("utf-8"))
        text = result.get("response", "")
        parsed = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not parsed:
            return None
        data = json.loads(parsed.group(0))
        return data.get("analysis"), float(data.get("score", 0.0))
    except Exception:  # noqa: BLE001 - LLM failure must not crash the stage
        return None


def assign_tier(score: float, prefs: Dict[str, Any]) -> str:
    """Map a score to a priority tier using configured thresholds."""
    thresholds = prefs.get("thresholds", {})
    if score >= thresholds.get("high", 70):
        return "high"
    if score >= thresholds.get("medium", 45):
        return "medium"
    return "low"


def curate(
    jobs: List[RawJob],
    prefs: Dict[str, Any],
    use_llm: bool = True,
    logger: Optional[logging.Logger] = None,
) -> List[ScoredJob]:
    """Score and filter the raw jobs; LLM enrichment is best-effort."""
    logger = logger or logging.getLogger("curator")
    model = ollama_available() if use_llm else None
    profile: Optional[Dict[str, Any]] = None
    if use_llm and model:
        logger.info("Ollama available; model: %s", model)
        from cv import load_profile

        profile = load_profile(logger=logger)
        if profile:
            logger.info(
                "CV profile loaded: %d skills, %d role hits",
                len(profile.get("skills", [])),
                len(profile.get("role_hits", [])),
            )
    elif use_llm:
        logger.info("Ollama unavailable; using deterministic rule-based scoring only.")

    curated: List[ScoredJob] = []
    for job in jobs:
        scored = deterministic_score(job, prefs)
        if use_llm and model:
            result = llm_analysis(job, prefs, model, profile)
            if result:
                analysis, llm_score = result
                scored.llm_analysis = analysis
                scored.score = round((scored.score * 0.7) + (llm_score * 0.3), 1)
        if scored.location_verdict == "excluded":
            scored.keep = False
        scored.tier = assign_tier(scored.score, prefs)
        curated.append(scored)
    return curated


def write_scored_jobs(jobs: List[ScoredJob], path: Path = SCORED_JOBS_PATH) -> None:
    """Persist scored jobs to the curator artifact file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [job.to_dict() for job in jobs]
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def parse_args(argv: List[str]) -> argparse.Namespace:
    """Parse command-line arguments for the curator stage."""
    parser = argparse.ArgumentParser(description="Analyze, score, and filter raw job listings.")
    parser.add_argument("--no-llm", action="store_true", help="Skip local LLM enrichment.")
    parser.add_argument("--config", type=Path, default=CONFIG_PATH, help="User preferences path.")
    parser.add_argument("--input", type=Path, default=RAW_JOBS_PATH, help="Raw jobs artifact.")
    parser.add_argument("--output", type=Path, default=SCORED_JOBS_PATH, help="Output artifact path.")
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable DEBUG logging.")
    return parser.parse_args(argv)


def main(argv: List[str] | None = None) -> int:
    """CLI entry point for the curator stage."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    logger = setup_logging("curator", args.verbose)
    started = time.monotonic()
    prefs = load_prefs(args.config)
    jobs = load_raw_jobs(args.input)
    if not jobs:
        print(f"No raw jobs found at {args.input}; run the fetcher first.")
        return 0
    curated = curate(jobs, prefs, use_llm=not args.no_llm, logger=logger)
    kept = [job for job in curated if job.keep]
    write_scored_jobs(curated, args.output)
    model = ollama_available() if not args.no_llm else None
    profile_path = Path(__file__).resolve().parent.parent / "output" / "cv_profile.json"
    record_stage(
        "curator",
        {
            "stage": "curator",
            "status": "ok",
            "started": stamp(),
            "finished": stamp(),
            "duration_seconds": round(time.monotonic() - started, 1),
            "jobs_in": len(jobs),
            "kept": len(kept),
            "excluded": len(curated) - len(kept),
            "llm": model or "off",
            "cv_profile": profile_path.exists(),
        },
    )
    print(f"Scored {len(curated)} jobs ({len(kept)} kept) -> {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

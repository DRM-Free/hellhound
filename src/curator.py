"""Curator stage: analyze, score, and filter raw listings against user prefs.

Scoring is deterministic and rule-based. When a local LLM (Ollama or
llama.cpp, same stack as willhaben-plus) is available, its analysis enriches
the score; when it is not, the curator degrades gracefully and never fails
the pipeline.

The LLM endpoint is OpenAI-compatible and configured with the same env vars
as willhaben-plus: LLM_API_BASE_URL, LLM_API_KEY, LLM_MODEL (default
qwen2.5-coder:7b-64k, the model already present in the local Ollama store).

Preferences are loaded from config/user_prefs.json at runtime and are never
hardcoded in this module or in LLM prompts.

Artifact: output/scored_jobs.json
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from schema import RawJob, ScoredJob
from status import record_stage, setup_logging, stamp
from llm import available as _llm_available, chat as _llm_chat, settings as _llm_settings
from decisionlog import LEDGER_PATH, append as log_decision, input_sha, run_id, stamp as dl_stamp

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = REPO_ROOT / "config" / "user_prefs.json"
OUTPUT_DIR = REPO_ROOT / "output"
RAW_JOBS_PATH = OUTPUT_DIR / "raw_jobs.json"
SCORED_JOBS_PATH = OUTPUT_DIR / "scored_jobs.json"

LLM_TIMEOUT = 60

SYSTEM_PROMPT = (
    "You are a job listing filter. A candidate describes target roles, skills, "
    'and locations. Assess only the job provided and reply with ONLY a JSON '
    'object: {"score": <int 0-100>, "analysis": "<short sentence>"}. '
    "Score how well the job fits the candidate; a poor fit scores low."
)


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
    """Return the user skills present in a job's text."""
    haystack = _text(job).lower()
    skills = prefs.get("skills", [])
    return [skill for skill in skills if skill.lower() in haystack]


def _location_verdict(job: RawJob, prefs: Dict[str, Any]) -> Tuple[str, float]:
    """Classify location against allowed/excluded lists. Returns (verdict, weight)."""
    location = job.location.lower()
    excluded = prefs.get("locations", {}).get("strictly_excluded", [])
    if any(term.lower() in location for term in excluded):
        return ("excluded", 0.0)
    # Country-anchored remote phrased in the description (e.g. "remote from
    # Spain") cannot be expressed as a location field; match phrases in the
    # full text so the offer is dropped before review.
    description_excluded = prefs.get("locations", {}).get("description_exclusions", [])
    if any(term.lower() in _text(job).lower() for term in description_excluded):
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
    """Return True if a target role phrase appears in the title."""
    title = job.title.lower()
    roles = [role.lower() for role in prefs.get("target_roles", [])]
    return any(role in title for role in roles)


def _domain_excluded(job: RawJob, prefs: Dict[str, Any]) -> bool:
    """Return True if the title clearly belongs to an excluded discipline.

    Disciplines like devops, security, design, sales, support, or finance
    are deterministic mismatches for this candidate; a few ML keywords in the
    description do not make them relevant.
    """
    title = job.title.lower()
    domains = prefs.get("relevance", {}).get("excluded_domains", [])
    return any(re.search(rf"\b{re.escape(term)}\b", title) for term in domains)


def _seniority_penalty(job: RawJob, prefs: Dict[str, Any]) -> float:
    """Return a score penalty when the role targets a higher seniority level.

    Penalty, not exclusion: a role the candidate would still consider stays
    visible, just ranked lower. Signals: seniority markers in the title (the
    strong signal), targeted seniority phrases in the description (a title can
    say "Product Engineer" while the body asks for "mid-level to senior"), and
    explicit "N+ years" requirements for a candidate with ~3 years.
    """
    markers = prefs.get("relevance", {}).get("seniority_markers", [])
    phrases = prefs.get("relevance", {}).get("seniority_phrases", [])
    per_marker = prefs.get("relevance", {}).get("seniority_penalty", 12)

    title = job.title.lower()
    text = _text(job).lower()
    hits = sum(1 for term in markers if _has_term(title, term))
    if phrases and any(_has_term(text, phrase) for phrase in phrases):
        hits += 1
    years = [int(n) for n in re.findall(r"(\d{1,2})\s*\+?\s*(?:years|yrs)", text)]
    if years and max(years) >= 5:
        hits += 1

    return min(per_marker * hits, per_marker * 3)


_VISION_TERMS = ["computer vision", "vision", "sensor", "image", "object detection", "segmentation"]
_LLM_TERMS = ["large language model", "generative ai", "genai", "llm"]
_VLM_TERMS = ["vision language model", "vlm", "multimodal"]


def _has_term(text: str, term: str) -> bool:
    """Word-boundary term match, so 'vision' does not match 'provision'."""
    return re.search(rf"\b{re.escape(term)}\b", text) is not None


def _focus_score(job: RawJob, prefs: Dict[str, Any]) -> float:
    """Ranking bonus/penalty from the candidate's mission focus preferences.

    Rewards multidisciplinary, real-world-impact domains (vision, sensors,
    medical, agriculture, engineering) and penalizes deferred ones (pure LLM,
    cloud pipelines, finance, advertising). Vision-first ordering: vision/
    sensor offers get an extra boost; pure-LLM offers are penalized unless
    they are vision-language/multimodal. Term lists and weights come from
    config; the result is capped at `focus.max_focus`.
    """
    focus = prefs.get("focus", {})
    text = _text(job).lower()
    title = job.title.lower()

    preferred = focus.get("preferred_domains", [])
    deferred = focus.get("deferred_domains", [])
    vision_terms = focus.get("vision_terms", _VISION_TERMS)
    llm_terms = focus.get("llm_terms", _LLM_TERMS)
    vlm_terms = focus.get("vlm_terms", _VLM_TERMS)

    score = 0.0
    for term in preferred:
        if _has_term(text, term):
            score += focus.get("preferred_boost", 12)
    for term in deferred:
        if _has_term(text, term):
            score -= focus.get("deferred_penalty", 12)
    if focus.get("vision_first"):
        # Strong vision/LLM signals are judged on the title, where they are
        # unambiguous — descriptions routinely list many subfields in passing.
        if any(_has_term(title, term) for term in vision_terms):
            score += focus.get("vision_boost", 22)
        if any(_has_term(title, term) for term in llm_terms) and not any(
            _has_term(title, term) for term in vlm_terms
        ):
            score -= focus.get("llm_penalty", 22)

    cap = focus.get("max_focus", 50)
    return max(-cap, min(cap, score))


def deterministic_score(job: RawJob, prefs: Dict[str, Any]) -> ScoredJob:
    """Score a raw job using only deterministic rules."""
    weights = prefs.get("scoring", {})
    role_w = weights.get("role_weight", 30)
    skill_w = weights.get("skill_weight", 40)
    loc_w = weights.get("location_weight", 30)

    role_component = role_w if _role_hit(job, prefs) else 0.0

    skills = _matched_skills(job, prefs)
    skill_hits = min(len(skills), 5) / 5.0
    skill_component = skill_w * skill_hits

    location_verdict, location_weight = _location_verdict(job, prefs)
    location_component = loc_w * location_weight

    flags = _anti_goal_flags(job, prefs)
    seniority = _seniority_penalty(job, prefs)
    focus = _focus_score(job, prefs)

    score = role_component + skill_component + location_component + focus - seniority
    score = round(max(0.0, min(100.0, score)), 1)

    return ScoredJob(
        raw=job,
        score=score,
        tier=assign_tier(score, prefs),
        matched_skills=skills,
        location_verdict=location_verdict,
        anti_goal_flags=flags,
    )


def llm_settings() -> Dict[str, Any]:
    """Return the LLM connection settings (same env contract as willhaben-plus)."""
    return _llm_settings()


def llm_available(settings: Optional[Dict[str, Any]] = None) -> Optional[str]:
    """Return the configured model if an OpenAI-compatible endpoint is reachable.

    Returns None when the endpoint is unreachable, so the curator degrades to
    deterministic scoring.
    """
    return _llm_available(settings)


def build_prompt(
    job: RawJob,
    prefs: Dict[str, Any],
    profile: Optional[Dict[str, Any]] = None,
) -> str:
    """Assemble the LLM curation user prompt from a job, preferences, and CV profile."""
    lines = [
        "You curate job postings against a candidate profile. ",
        "Assess only the job described below. ",
        f"Candidate target roles: {json.dumps(prefs.get('target_roles', []))}. ",
        f"Candidate skills: {json.dumps(prefs.get('skills', []))}. ",
        f"Allowed locations: {json.dumps(prefs.get('locations', {}).get('allowed', []))}. ",
    ]
    if prefs.get("focus"):
        lines.append(
            f"Candidate mission focus: {json.dumps(prefs['focus'], ensure_ascii=False)}. "
        )
    if profile:
        lines.append(
            f"Candidate CV-derived profile: {json.dumps(profile, ensure_ascii=False)}. "
        )
    lines += [
        "Rate the fit with a single JSON object in your reply.\n",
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
    settings: Optional[Dict[str, Any]] = None,
) -> Optional[Tuple[str, float]]:
    """Ask the local LLM for an analysis and 0-100 fit score. Returns None on failure.

    Uses the OpenAI-compatible chat/completions endpoint (same stack as
    willhaben-plus), so Ollama and llama.cpp both work.
    """
    settings = settings or llm_settings()
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_prompt(job, prefs, profile)},
    ]
    text = _llm_chat(messages, model=model, cfg=settings)
    if text is None:
        return None
    parsed = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not parsed:
        return None
    try:
        data = json.loads(parsed.group(0))
        return data.get("analysis"), float(data.get("score", 0.0))
    except (ValueError, json.JSONDecodeError):  # noqa: BLE001 - LLM failure must not crash the stage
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
    ledger_path: Optional[Path] = None,
) -> Tuple[List[ScoredJob], Dict[str, Any]]:
    """Score, filter, and enrich raw jobs.

    Returns (curated, filter_stats). Filter stats describe the LLM relevance
    filter when it ran (Stage B): judged/dropped counts. LLM decisions
    (filter verdicts and score enrichment) are appended to the decision
    ledger for later model comparison.
    """
    logger = logger or logging.getLogger("curator")
    ledger = ledger_path or LEDGER_PATH
    model = llm_available() if use_llm else None
    profile: Optional[Dict[str, Any]] = None
    filter_stats: Dict[str, Any] = {"judged": 0, "dropped": 0}
    if use_llm and model:
        logger.info("LLM available; model: %s", model)
        from cv import load_profile

        profile = load_profile(logger=logger)
        if profile:
            logger.info(
                "CV profile loaded: %d skills, %d role hits",
                len(profile.get("skills", [])),
                len(profile.get("role_hits", [])),
            )
    elif use_llm:
        logger.info("LLM unavailable; using deterministic rule-based scoring only.")

    curated: List[ScoredJob] = []
    for job in jobs:
        scored = deterministic_score(job, prefs)
        if scored.location_verdict == "excluded" or _domain_excluded(job, prefs):
            scored.keep = False
        scored.tier = assign_tier(scored.score, prefs)
        curated.append(scored)

    if use_llm and model:
        from filter_llm import annotate as filter_annotate
        from filter_llm import filter_offers

        candidates = [scored for scored in curated if scored.keep]
        verdicts, reasons = filter_offers(candidates, prefs, profile, model=model)
        filter_stats = {
            "judged": len(candidates),
            "flagged": filter_annotate(verdicts, reasons, candidates),
        }
        logger.info(
            "LLM filter: judged %d, flagged %d likely-irrelevant",
            filter_stats["judged"],
            filter_stats["flagged"],
        )
        rid = run_id()
        for candidate in candidates:
            log_decision(
                {
                    "kind": "filter",
                    "run_id": rid,
                    "ts": dl_stamp(),
                    "model": model,
                    "uid": candidate.raw.uid,
                    "input_sha": input_sha(candidate),
                    "verdict": verdicts.get(candidate.raw.uid, "KEEP"),
                    "reason": reasons.get(candidate.raw.uid, ""),
                },
                ledger,
            )

    for scored in curated:
        if not scored.keep:
            continue
        if use_llm and model:
            result = llm_analysis(scored.raw, prefs, model, profile)
            if result:
                analysis, llm_score = result
                scored.llm_analysis = analysis
                scored.score = round((scored.score * 0.7) + (llm_score * 0.3), 1)
                log_decision(
                    {
                        "kind": "enrichment",
                        "run_id": run_id(),
                        "ts": dl_stamp(),
                        "model": model,
                        "uid": scored.raw.uid,
                        "input_sha": input_sha(scored),
                        "llm_score": llm_score,
                        "analysis": analysis,
                    },
                    ledger,
                )
        scored.tier = assign_tier(scored.score, prefs)
    return curated, filter_stats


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
    curated, filter_stats = curate(jobs, prefs, use_llm=not args.no_llm, logger=logger)
    kept = [job for job in curated if job.keep]
    write_scored_jobs(curated, args.output)
    model = llm_available() if not args.no_llm else None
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
            "llm_filter": filter_stats,
            "cv_profile": profile_path.exists(),
        },
    )
    print(f"Scored {len(curated)} jobs ({len(kept)} kept) -> {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

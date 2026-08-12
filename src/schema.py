"""Shared schema types for the job curation pipeline.

Modules must not import each other; this module is the single place where
JSON artifact schemas are defined.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class RawJob:
    """A raw listing as ingested from a public platform endpoint."""

    source: str
    external_id: str
    title: str
    company: str
    location: str
    url: str
    description: str = ""
    posted_at: str = ""
    tags: List[str] = field(default_factory=list)

    @property
    def uid(self) -> str:
        return f"{self.source}:{self.external_id}"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RawJob":
        return cls(**data)


@dataclass
class ScoredJob:
    """A raw listing enriched with a curatorial score and verdict."""

    raw: RawJob
    score: float = 0.0
    tier: str = "low"
    matched_skills: List[str] = field(default_factory=list)
    location_verdict: str = ""
    anti_goal_flags: List[str] = field(default_factory=list)
    llm_analysis: Optional[str] = None
    keep: bool = True
    llm_verdict: str = ""
    llm_drop_reason: str = ""

    @property
    def llm_drop(self) -> bool:
        """Backwards-compatible flag: True when the agent judged the offer DROP."""
        return self.llm_verdict == "DROP"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "raw": self.raw.to_dict(),
            "score": round(self.score, 1),
            "tier": self.tier,
            "matched_skills": self.matched_skills,
            "location_verdict": self.location_verdict,
            "anti_goal_flags": self.anti_goal_flags,
            "llm_analysis": self.llm_analysis,
            "keep": self.keep,
            "llm_verdict": self.llm_verdict,
            "llm_drop_reason": self.llm_drop_reason,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ScoredJob":
        verdict = data.get("llm_verdict", "")
        if not verdict and data.get("llm_drop"):
            verdict = "DROP"
        return cls(
            raw=RawJob.from_dict(data["raw"]),
            score=data["score"],
            tier=data["tier"],
            matched_skills=data.get("matched_skills", []),
            location_verdict=data.get("location_verdict", ""),
            anti_goal_flags=data.get("anti_goal_flags", []),
            llm_analysis=data.get("llm_analysis"),
            keep=data.get("keep", True),
            llm_verdict=verdict,
            llm_drop_reason=data.get("llm_drop_reason", ""),
        )

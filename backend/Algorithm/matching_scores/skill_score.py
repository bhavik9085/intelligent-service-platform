"""
Required Skill Scorer and Preferred Skill Scorer.

Computes independent suitability scores for requested required/preferred skills
against a provider's capabilities approved for the requested service type.

Score formula (0–100):

    Score = 100 * Σ(relevance_i × match_i) / Σ(relevance_i)

where match_i is 1 for an exact approved skill match, otherwise 0.

No fuzzy matching, aliases, or cross-service-type credit is applied.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from Algorithm.step1_candidate_retrieval import skill_name


def normalize_skill(value: Any) -> str:
    """Canonical key for exact skill comparison (case/punct insensitive)."""
    return re.sub(r"[^a-z0-9]+", "", str(value or "").casefold())


# Backwards-compatible alias for older call sites.
_normalize_skill = normalize_skill


@dataclass(frozen=True)
class SkillMatchBreakdownItem:
    skill: str
    relevance_score: int
    matched: bool
    contribution: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SkillScoreResult:
    """Result for one skill category (required or preferred)."""

    applicable: bool
    score: Optional[float]
    breakdown: List[SkillMatchBreakdownItem] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "applicable": self.applicable,
            "score": self.score,
            "breakdown": [item.to_dict() for item in self.breakdown],
        }


@dataclass(frozen=True)
class ProviderSkillScores:
    required_skills_score: Optional[float]
    preferred_skills_score: Optional[float]
    required_skills: SkillScoreResult
    preferred_skills: SkillScoreResult

    def to_dict(self) -> Dict[str, Any]:
        return {
            "required_skills_score": self.required_skills_score,
            "preferred_skills_score": self.preferred_skills_score,
            "required_skills": self.required_skills.to_dict(),
            "preferred_skills": self.preferred_skills.to_dict(),
        }


def dedupe_requested_skills(
    requested_skills: Sequence[Dict[str, Any]] | None,
) -> List[Dict[str, Any]]:
    """
    Keep the first occurrence of each requested skill.

    Prevents duplicate skill counting on the request side without mutating
    the original customer requirements list.
    """
    seen: set[str] = set()
    unique: List[Dict[str, Any]] = []
    for item in requested_skills or []:
        if not isinstance(item, dict):
            continue
        name = skill_name(item)
        if not name:
            continue
        key = normalize_skill(name)
        if not key or key in seen:
            continue
        try:
            relevance = int(round(float(item.get("relevance_score"))))
        except (TypeError, ValueError):
            continue
        if relevance < 0:
            continue
        seen.add(key)
        unique.append({"skill": name, "relevance_score": relevance})
    return unique


# Backwards-compatible alias.
_dedupe_requested_skills = dedupe_requested_skills


def _approved_provider_skill_keys(
    provider_capabilities: Sequence[Dict[str, Any]] | None,
    service_type_id: str,
) -> set[str]:
    """
    Build the set of provider skills approved for the requested service type.

    Skills registered under another service type receive no credit. Duplicate
    capability rows collapse to a single membership check.
    """
    approved: set[str] = set()
    expected = str(service_type_id or "")
    for cap in provider_capabilities or []:
        if not isinstance(cap, dict):
            continue
        if str(cap.get("service_type_id") or "") != expected:
            continue
        key = normalize_skill(cap.get("skill_name"))
        if key:
            approved.add(key)
    return approved


def score_skills(
    requested_skills: Sequence[Dict[str, Any]] | None,
    provider_capabilities: Sequence[Dict[str, Any]] | None,
    service_type_id: str,
) -> SkillScoreResult:
    """
    Score one skill list (required or preferred) against provider capabilities.

    Returns score=None with applicable=False when no skills were requested.
    Returns 0 when skills were requested but the provider has no matches.
    """
    requested = dedupe_requested_skills(requested_skills)
    if not requested:
        return SkillScoreResult(applicable=False, score=None, breakdown=[])

    total_relevance = sum(item["relevance_score"] for item in requested)
    if total_relevance <= 0:
        return SkillScoreResult(applicable=False, score=None, breakdown=[])

    approved = _approved_provider_skill_keys(provider_capabilities, service_type_id)
    weighted_match = 0.0
    breakdown: List[SkillMatchBreakdownItem] = []

    for item in requested:
        matched = normalize_skill(item["skill"]) in approved
        match_i = 1 if matched else 0
        contribution = float(item["relevance_score"] * match_i)
        weighted_match += contribution
        breakdown.append(
            SkillMatchBreakdownItem(
                skill=item["skill"],
                relevance_score=item["relevance_score"],
                matched=matched,
                contribution=contribution,
            )
        )

    raw_score = 100.0 * weighted_match / total_relevance
    score = max(0.0, min(100.0, round(raw_score, 4)))
    return SkillScoreResult(applicable=True, score=score, breakdown=breakdown)


def score_required_skills(
    requested_skills: Sequence[Dict[str, Any]] | None,
    provider_capabilities: Sequence[Dict[str, Any]] | None,
    service_type_id: str,
) -> SkillScoreResult:
    """Required Skill Scorer."""
    return score_skills(requested_skills, provider_capabilities, service_type_id)


def score_preferred_skills(
    requested_skills: Sequence[Dict[str, Any]] | None,
    provider_capabilities: Sequence[Dict[str, Any]] | None,
    service_type_id: str,
) -> SkillScoreResult:
    """Preferred Skill Scorer."""
    return score_skills(requested_skills, provider_capabilities, service_type_id)


def score_provider_skills(
    *,
    required_skills: Sequence[Dict[str, Any]] | None,
    preferred_skills: Sequence[Dict[str, Any]] | None,
    provider_capabilities: Sequence[Dict[str, Any]] | None,
    service_type_id: str,
) -> ProviderSkillScores:
    """
    Compute independent required and preferred skill scores for one provider.

    Does not mutate the original request skill lists or provider capabilities.
    """
    required = score_required_skills(
        required_skills, provider_capabilities, service_type_id
    )
    preferred = score_preferred_skills(
        preferred_skills, provider_capabilities, service_type_id
    )
    return ProviderSkillScores(
        required_skills_score=required.score,
        preferred_skills_score=preferred.score,
        required_skills=required,
        preferred_skills=preferred,
    )

"""
Experience Scorer.

Scores provider years_experience for requested skills under the requested
service type, independently of required/preferred skill match scoring.

Per-skill scores E_i are relevance-weighted:

    S_E = Σ(R_i × E_i) / Σ R_i

Missing experience is never treated as zero. Explicit zero years is recorded.
Benchmark resolution is service-type first; skill-specific only when explicit.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Union

logger = logging.getLogger(__name__)

from Algorithm.matching_scores.experience_benchmarks import (
    BenchmarkResolution,
    ServiceSkillBenchmarks,
    ServiceTypeBenchmarks,
    resolve_experience_benchmark,
    split_benchmark_config,
)
from Algorithm.matching_scores.skill_score import dedupe_requested_skills, normalize_skill

Direction = str  # maximize | minimize | target | neutral

_VALID_DIRECTIONS = frozenset({"maximize", "minimize", "target", "neutral"})

# Per-skill data_status values
STATUS_RECORDED_POSITIVE = "recorded_positive"
STATUS_RECORDED_ZERO = "recorded_zero"
STATUS_MISSING_EXPERIENCE = "missing_experience"
STATUS_BENCHMARK_NOT_CONFIGURED = "benchmark_not_configured"

# Top-level result status values
RESULT_OK = "ok"
RESULT_NOT_APPLICABLE = "not_applicable"
RESULT_BENCHMARK_NOT_CONFIGURED = "benchmark_not_configured"


@dataclass(frozen=True)
class ExperienceBreakdownItem:
    skill_key: str
    relevance: int
    years_experience: Optional[float]
    benchmark_used: Optional[float]
    calculated_score: Optional[float]
    data_status: str
    benchmark_source: Optional[str] = None
    direction: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        years_display: Any = (
            "unknown" if self.years_experience is None else self.years_experience
        )
        return {
            "skill_key": self.skill_key,
            "relevance": self.relevance,
            "years_experience": self.years_experience,
            "years": years_display,
            "benchmark_used": self.benchmark_used,
            "calculated_score": self.calculated_score,
            "data_status": self.data_status,
            "benchmark_source": self.benchmark_source,
            "direction": self.direction,
            # Compatibility aliases used by the current matchings UI.
            "skill": self.skill_key,
            "relevance_score": self.relevance,
            "score": self.calculated_score,
            "evidence_status": self.data_status,
            "benchmark_years": self.benchmark_used,
        }


@dataclass(frozen=True)
class ExperienceScoreResult:
    experience_score: Optional[float]
    experience_coverage: float
    direction: str
    breakdown: List[ExperienceBreakdownItem] = field(default_factory=list)
    applicable: bool = True
    status: str = RESULT_OK
    configuration_error: Optional[str] = None
    debug_input: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "applicable": self.applicable,
            "status": self.status,
            "configuration_error": self.configuration_error,
            "experience_score": self.experience_score,
            "experience_coverage": self.experience_coverage,
            "direction": self.direction,
            "debug_input": dict(self.debug_input),
            "breakdown": [item.to_dict() for item in self.breakdown],
        }


def _clamp_score(value: float) -> float:
    return max(0.0, min(100.0, round(value, 4)))


def _unwrap_parameter_value(value: Any) -> Any:
    if isinstance(value, dict) and "value" in value and (
        "status" in value or len(value) <= 3
    ):
        return value.get("value")
    return value


def parse_experience_preferences(raw: Any) -> Dict[str, Any]:
    """
    Normalize experience_preferences into {direction, importance, target}.

    Supports the current object schema and legacy string importance values.
    """
    value = _unwrap_parameter_value(raw)
    if isinstance(value, str):
        importance = value.strip().casefold()
        if importance not in {"low", "medium", "high"}:
            importance = "medium"
        return {"direction": "neutral", "importance": importance, "target": None}

    if not isinstance(value, dict):
        return {"direction": "neutral", "importance": "medium", "target": None}

    direction = str(value.get("direction") or "neutral").strip().casefold()
    if direction not in _VALID_DIRECTIONS:
        direction = "neutral"

    importance = str(value.get("importance") or "medium").strip().casefold()
    if importance not in {"low", "medium", "high"}:
        importance = "medium"

    target_raw = value.get("target")
    target: Optional[float]
    if target_raw is None or target_raw == "":
        target = None
    else:
        try:
            target = float(target_raw)
            if target < 0:
                target = None
        except (TypeError, ValueError):
            target = None

    return {"direction": direction, "importance": importance, "target": target}


def parse_experience_requirement(raw: Any) -> Dict[str, Any]:
    """Normalize optional experience_requirement into a plain dict."""
    value = _unwrap_parameter_value(raw)
    if value is None:
        return {}
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return {"target": float(value)}
    if isinstance(value, dict):
        return dict(value)
    return {}


def resolve_preference_direction(
    preferences: Mapping[str, Any],
    experience_requirement: Optional[Mapping[str, Any]] = None,
) -> tuple[str, Optional[float], Optional[float], Optional[float]]:
    """
    Resolve scoring mode and optional target/range.

    Returns (direction, target, min_years, max_years).

    A numeric target or requirement range selects `target` mode even when the
    stored preference direction is maximize/minimize/neutral (e.g. "about 5
    years" or "fresher" with target=0).
    """
    prefs = preferences if isinstance(preferences, Mapping) else {}
    requirement = (
        experience_requirement if isinstance(experience_requirement, Mapping) else {}
    )

    direction = str(prefs.get("direction") or "neutral").strip().casefold()
    if direction not in _VALID_DIRECTIONS:
        direction = "neutral"

    target: Optional[float] = None
    raw_target = prefs.get("target")
    if raw_target is not None:
        try:
            target = float(raw_target)
        except (TypeError, ValueError):
            target = None
    if target is None:
        for key in ("target", "target_years", "years"):
            if requirement.get(key) is None:
                continue
            try:
                target = float(requirement.get(key))
            except (TypeError, ValueError):
                target = None
            break

    min_years: Optional[float] = None
    max_years: Optional[float] = None
    for out_key, aliases in (
        ("min", ("min_years", "min")),
        ("max", ("max_years", "max")),
    ):
        raw = None
        for alias in aliases:
            if requirement.get(alias) is not None:
                raw = requirement.get(alias)
                break
        if raw is None:
            continue
        try:
            parsed = float(raw)
        except (TypeError, ValueError):
            continue
        if out_key == "min":
            min_years = parsed
        else:
            max_years = parsed

    if (
        direction == "target"
        or target is not None
        or min_years is not None
        or max_years is not None
    ):
        return "target", target, min_years, max_years

    return direction, None, None, None


def score_years_for_direction(
    *,
    years: float,
    direction: str,
    benchmark: Optional[float],
    target: Optional[float] = None,
    min_years: Optional[float] = None,
    max_years: Optional[float] = None,
) -> Optional[float]:
    """
    Normalize recorded years into a 0–100 score for one preference direction.

    Uses logarithmic diminishing returns against a configured benchmark:
      maximize / neutral: 100 * (1 - exp(-years / B))
      minimize:           100 * exp(-years / B)
      target:             100 * exp(-((years - target) / B)^2)
                          (or range peak with the same B scale)

    Returns None when no configured benchmark is available. Never invents one.
    """
    if benchmark is None or benchmark <= 0:
        return None

    if direction == "target":
        if min_years is not None and max_years is not None:
            if min_years <= years <= max_years:
                return 100.0
            if years < min_years:
                distance = min_years - years
            else:
                distance = years - max_years
            return _clamp_score(100.0 * math.exp(-((distance / benchmark) ** 2)))

        if target is None:
            if min_years is not None:
                target = min_years
            elif max_years is not None:
                target = max_years
            else:
                return None
        return _clamp_score(
            100.0 * math.exp(-(((years - float(target)) / benchmark) ** 2))
        )

    if direction == "maximize":
        return _clamp_score(100.0 * (1.0 - math.exp(-years / benchmark)))

    if direction == "minimize":
        return _clamp_score(100.0 * math.exp(-years / benchmark))

    # neutral / default suitability: soft maximize.
    if direction == "neutral":
        return _clamp_score(100.0 * (1.0 - math.exp(-years / benchmark)))

    return None


def _provider_years_by_skill(
    provider_capabilities: Sequence[Dict[str, Any]] | None,
    service_type_id: str,
) -> Dict[str, Optional[float]]:
    """
    Map normalized skill -> years_experience for the requested service type.

    If multiple capability rows exist for the same skill, keep the first
    recorded value; an explicit numeric value wins over a prior missing
    placeholder when the first row had no years.
    """
    years_by_skill: Dict[str, Optional[float]] = {}
    expected = str(service_type_id or "")
    for cap in provider_capabilities or []:
        if not isinstance(cap, dict):
            continue
        if str(cap.get("service_type_id") or "") != expected:
            continue
        key = normalize_skill(cap.get("skill_name"))
        if not key:
            continue
        raw = cap.get("years_experience")
        if raw is None or raw == "":
            years: Optional[float] = None
        else:
            try:
                years = float(raw)
                if years < 0:
                    years = None
            except (TypeError, ValueError):
                years = None

        if key not in years_by_skill:
            years_by_skill[key] = years
        elif years_by_skill[key] is None and years is not None:
            years_by_skill[key] = years
    return years_by_skill


def _relevant_requested_skills(
    required_skills: Sequence[Dict[str, Any]] | None,
    preferred_skills: Sequence[Dict[str, Any]] | None,
) -> List[Dict[str, Any]]:
    """Required first, then preferred; duplicates kept once (required wins)."""
    combined: List[Dict[str, Any]] = []
    for group in (required_skills, preferred_skills):
        for item in group or []:
            if isinstance(item, dict):
                combined.append(item)
    return dedupe_requested_skills(combined)


def _empty_result(
    *,
    direction: str,
    applicable: bool,
    status: str,
    configuration_error: Optional[str] = None,
    coverage: float = 0.0,
    breakdown: Optional[List[ExperienceBreakdownItem]] = None,
    debug_input: Optional[Dict[str, Any]] = None,
) -> ExperienceScoreResult:
    return ExperienceScoreResult(
        experience_score=None,
        experience_coverage=coverage,
        direction=direction,
        breakdown=list(breakdown or []),
        applicable=applicable,
        status=status,
        configuration_error=configuration_error,
        debug_input=dict(debug_input or {}),
    )


def score_provider_experience(
    *,
    required_skills: Sequence[Dict[str, Any]] | None,
    preferred_skills: Sequence[Dict[str, Any]] | None,
    provider_capabilities: Sequence[Dict[str, Any]] | None,
    service_type_id: str,
    service_type: str,
    experience_preferences: Any = None,
    experience_requirement: Any = None,
    skill_benchmarks: Optional[ServiceSkillBenchmarks] = None,
    service_type_benchmarks: Optional[ServiceTypeBenchmarks] = None,
    # Legacy aliases
    benchmarks: Optional[Union[ServiceSkillBenchmarks, Mapping[str, float]]] = None,
    service_defaults: Optional[ServiceTypeBenchmarks] = None,
) -> ExperienceScoreResult:
    """
    Compute experience_score and experience_coverage for one provider.

    Does not mutate customer requirements or provider capabilities.
    Independent from required/preferred skill coverage scores.
    """
    prefs = parse_experience_preferences(experience_preferences)
    requirement = parse_experience_requirement(experience_requirement)
    direction, target, min_years, max_years = resolve_preference_direction(
        prefs, requirement
    )

    debug_input: Dict[str, Any] = {
        "raw_experience_preferences": experience_preferences,
        "raw_experience_requirement": experience_requirement,
        "parsed_preferences": prefs,
        "parsed_requirement": requirement,
        "resolved_direction": direction,
        "resolved_target": target,
        "resolved_min_years": min_years,
        "resolved_max_years": max_years,
        "service_type": service_type,
        "service_type_id": service_type_id,
        "required_skills": list(required_skills or []),
        "preferred_skills": list(preferred_skills or []),
    }
    logger.info(
        "[experience_scorer] input raw_prefs=%r parsed=%r resolved_direction=%s "
        "target=%r service_type=%s",
        experience_preferences,
        prefs,
        direction,
        target,
        service_type,
    )

    legacy_skills, legacy_services = split_benchmark_config(
        benchmarks if isinstance(benchmarks, Mapping) else None
    )
    resolved_skill_benchmarks = skill_benchmarks if skill_benchmarks is not None else legacy_skills
    resolved_service_benchmarks = (
        service_type_benchmarks
        if service_type_benchmarks is not None
        else (
            service_defaults if service_defaults is not None else legacy_services
        )
    )

    requested = _relevant_requested_skills(required_skills, preferred_skills)
    debug_input["requested_skills"] = requested
    if not requested:
        return _empty_result(
            direction=direction,
            applicable=False,
            status=RESULT_NOT_APPLICABLE,
            debug_input=debug_input,
        )

    total_relevance = sum(item["relevance_score"] for item in requested)
    if total_relevance <= 0:
        return _empty_result(
            direction=direction,
            applicable=False,
            status=RESULT_NOT_APPLICABLE,
            debug_input=debug_input,
        )

    years_by_skill = _provider_years_by_skill(provider_capabilities, service_type_id)
    breakdown: List[ExperienceBreakdownItem] = []
    scored_weight = 0.0
    scored_relevance = 0.0
    recorded_relevance = 0.0
    any_benchmark_configured = False
    recorded_without_benchmark = 0

    for item in requested:
        skill = item["skill"]
        relevance = int(item["relevance_score"])
        key = normalize_skill(skill)
        years = years_by_skill.get(key) if key in years_by_skill else None
        has_capability = key in years_by_skill

        resolution: BenchmarkResolution = resolve_experience_benchmark(
            service_type=service_type,
            skill=skill,
            experience_requirement=requirement,
            skill_benchmarks=resolved_skill_benchmarks,
            service_type_benchmarks=resolved_service_benchmarks,
        )
        if resolution.configured:
            any_benchmark_configured = True

        if not has_capability or years is None:
            # Coverage ignores missing provider records and is independent of
            # whether a benchmark exists for this skill.
            breakdown.append(
                ExperienceBreakdownItem(
                    skill_key=skill,
                    relevance=relevance,
                    years_experience=None,
                    benchmark_used=resolution.years,
                    calculated_score=None,
                    data_status=STATUS_MISSING_EXPERIENCE,
                    benchmark_source=resolution.source,
                    direction=direction,
                )
            )
            continue

        data_status = (
            STATUS_RECORDED_ZERO if years == 0 else STATUS_RECORDED_POSITIVE
        )
        # Coverage counts recorded experience even when score cannot be computed.
        recorded_relevance += relevance

        if not resolution.configured:
            recorded_without_benchmark += 1
            breakdown.append(
                ExperienceBreakdownItem(
                    skill_key=skill,
                    relevance=relevance,
                    years_experience=years,
                    benchmark_used=None,
                    calculated_score=None,
                    data_status=STATUS_BENCHMARK_NOT_CONFIGURED,
                    benchmark_source=None,
                    direction=direction,
                )
            )
            continue

        per_skill_score = score_years_for_direction(
            years=years,
            direction=direction,
            benchmark=resolution.years,
            target=target,
            min_years=min_years,
            max_years=max_years,
        )
        if per_skill_score is None:
            # Benchmark present but score still not calculable (e.g. target
            # mode without a usable target/range).
            recorded_without_benchmark += 1
            breakdown.append(
                ExperienceBreakdownItem(
                    skill_key=skill,
                    relevance=relevance,
                    years_experience=years,
                    benchmark_used=resolution.years,
                    calculated_score=None,
                    data_status=STATUS_BENCHMARK_NOT_CONFIGURED,
                    benchmark_source=resolution.source,
                    direction=direction,
                )
            )
            continue

        scored_weight += relevance * per_skill_score
        scored_relevance += relevance
        breakdown.append(
            ExperienceBreakdownItem(
                skill_key=skill,
                relevance=relevance,
                years_experience=years,
                benchmark_used=resolution.years,
                calculated_score=per_skill_score,
                data_status=data_status,
                benchmark_source=resolution.source,
                direction=direction,
            )
        )

    coverage = _clamp_score(100.0 * recorded_relevance / total_relevance)

    configuration_error: Optional[str] = None
    status = RESULT_OK
    if not any_benchmark_configured:
        configuration_error = (
            "No experience benchmark configured for service type "
            f"'{service_type}'. Configure a service-type benchmark "
            "(or explicit skill-specific benchmarks) before scoring."
        )
        status = RESULT_BENCHMARK_NOT_CONFIGURED
    elif scored_relevance <= 0 and recorded_without_benchmark > 0:
        configuration_error = (
            "Experience benchmarks are missing for all skills with recorded "
            f"experience under service type '{service_type}'."
        )
        status = RESULT_BENCHMARK_NOT_CONFIGURED

    if scored_relevance <= 0:
        return ExperienceScoreResult(
            experience_score=None,
            experience_coverage=coverage,
            direction=direction,
            breakdown=breakdown,
            applicable=True,
            status=status,
            configuration_error=configuration_error,
            debug_input=debug_input,
        )

    return ExperienceScoreResult(
        experience_score=_clamp_score(scored_weight / scored_relevance),
        experience_coverage=coverage,
        direction=direction,
        breakdown=breakdown,
        applicable=True,
        status=RESULT_OK,
        configuration_error=None,
        debug_input=debug_input,
    )

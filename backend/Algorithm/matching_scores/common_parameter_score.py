"""
Common Review-Based Parameter Scorer.

Scores a single request parameter from mapped review aspects using the same
math as reputation scoring:

  - confidence-weighted sentiment per aspect
  - equal importance across applicable aspects
  - Bayesian smoothing toward neutral prior 50
  - distinct review counting
  - optional customer preference direction

Used for weighted parameters that do not yet have a dedicated scorer
(skills, experience, location, budget, availability, reputation), when an
active parameter↔aspect mapping exists after service-taxonomy filtering.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set

from Algorithm.matching_scores.reputation_score import (
    DEFAULT_BAYESIAN_K,
    DEFAULT_TARGET_SCALE,
    AspectScoreDetail,
    ParameterReputationScore,
    filter_mappings_for_service,
    load_active_parameter_aspect_mappings,
    load_service_applicable_aspect_keys,
    normalize_parameter_weights,
    score_parameter_reputation,
)

# Parameters owned by dedicated scorers (or structural / free-text context).
# The common scorer must not replace those implementations.
DEDICATED_SCORER_PARAMETER_KEYS = frozenset(
    {
        "required_skills",
        "preferred_skills",
        "experience_preferences",
        "experience_requirement",
        "location",
        "budget",
        "timing",  # Availability Scorer
        "provider_reputation_preference",  # Reputation Scorer
        "service_type",
        "delivery_type",
        "customer_priorities",
        "problem_statement",
        "service_description",
        "reference_materials",
    }
)


@dataclass(frozen=True)
class CommonParameterScoreResult:
    """Standalone review-based score for one weighted request parameter."""

    parameter_key: str
    provider_id: str
    score: Optional[float]
    coverage: float
    distinct_review_count: int = 0
    direction: str = "maximize"
    reputation_score: Optional[float] = None
    mapped_aspect_count: int = 0
    scored_aspect_count: int = 0
    weight: float = 0.0
    aspects: Dict[str, AspectScoreDetail] = field(default_factory=dict)
    target: Optional[float] = None
    service_type_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "parameter_key": self.parameter_key,
            "provider_id": self.provider_id,
            "score": self.score,
            "coverage": self.coverage,
            "distinct_review_count": self.distinct_review_count,
            "direction": self.direction,
            "reputation_score": self.reputation_score,
            "mapped_aspect_count": self.mapped_aspect_count,
            "scored_aspect_count": self.scored_aspect_count,
            "weight": self.weight,
            "target": self.target,
            "service_type_id": self.service_type_id,
            "aspects": {
                key: detail.to_dict() for key, detail in self.aspects.items()
            },
        }


def is_dedicated_scorer_parameter(parameter_key: str) -> bool:
    key = str(parameter_key or "").strip().casefold()
    return key in {item.casefold() for item in DEDICATED_SCORER_PARAMETER_KEYS}


def _unwrap_parameter_value(value: Any) -> Any:
    if isinstance(value, dict) and "value" in value and (
        "status" in value or len(value) <= 3
    ):
        return value.get("value")
    return value


def resolve_parameter_preferences(
    *,
    parameter_key: str,
    request_parameters: Mapping[str, Any] | None = None,
    preferences: Any = None,
) -> Any:
    """
    Prefer an explicit preferences argument, then the parameter's own value
    when it looks like a direction object, else default maximize.
    """
    if preferences is not None:
        return preferences

    params = request_parameters if isinstance(request_parameters, Mapping) else {}
    raw = params.get(parameter_key)
    value = _unwrap_parameter_value(raw)
    if isinstance(value, Mapping) and (
        "direction" in value or "importance" in value or "target" in value
    ):
        return value
    return {"direction": "maximize", "importance": "medium"}


def resolve_mapped_aspects_for_parameter(
    *,
    parameter_key: str,
    parameter_aspect_map: Mapping[str, Sequence[str]] | None = None,
    service_type_id: Optional[str] = None,
    applicable_aspect_keys: Optional[Sequence[str]] = None,
    client: Any = None,
) -> List[str]:
    """
    Resolve service-filtered aspect keys for one parameter.

    Uses the provided map when present; otherwise loads active mappings via
    ``parameter_review_aspect_mapping`` and filters with
    ``parameter_service_taxonomy_mapping`` (general + service-specific).
    """
    key = str(parameter_key or "").strip()
    if not key:
        return []

    mappings: Dict[str, List[str]]
    if isinstance(parameter_aspect_map, Mapping) and parameter_aspect_map:
        mappings = {str(k): list(v) for k, v in parameter_aspect_map.items()}
        if applicable_aspect_keys is not None:
            mappings = filter_mappings_for_service(
                mappings, applicable_aspect_keys=applicable_aspect_keys
            )
        elif client is not None and service_type_id:
            applicable = load_service_applicable_aspect_keys(
                client, service_type_id
            )
            if applicable is not None:
                mappings = filter_mappings_for_service(
                    mappings, applicable_aspect_keys=applicable
                )
    elif client is not None:
        mappings = load_active_parameter_aspect_mappings(
            client,
            parameter_keys=[key],
            service_taxonomy_id=service_type_id,
            applicable_aspect_keys=applicable_aspect_keys,
        )
    else:
        mappings = {}

    aspects = mappings.get(key)
    if aspects is None:
        lowered = key.casefold()
        for candidate, values in mappings.items():
            if str(candidate).casefold() == lowered:
                aspects = values
                break
    return [str(a).strip() for a in (aspects or []) if str(a).strip()]


def resolve_common_scorer_parameter_keys(
    parameter_weights: Sequence[Mapping[str, Any]] | Mapping[str, Any] | None,
    parameter_aspect_map: Mapping[str, Sequence[str]] | None,
) -> List[str]:
    """
    Weighted parameters eligible for the common review-based scorer.

    Requires a positive generated weight and an active (service-filtered)
    aspect mapping. Dedicated-scorer parameters are excluded.
    """
    weights = normalize_parameter_weights(parameter_weights)
    mapping = parameter_aspect_map if isinstance(parameter_aspect_map, Mapping) else {}
    mapping_lower = {
        str(key).strip().casefold(): str(key).strip()
        for key in mapping
        if str(key).strip() and mapping.get(key)
    }

    keys: List[str] = []
    seen: Set[str] = set()
    for raw_key, weight in weights.items():
        key = str(raw_key or "").strip()
        if not key or weight <= 0:
            continue
        lowered = key.casefold()
        if lowered in seen or is_dedicated_scorer_parameter(key):
            continue
        mapped_key = mapping_lower.get(lowered)
        if mapped_key is None:
            continue
        aspects = mapping.get(mapped_key) or []
        if not aspects:
            continue
        seen.add(lowered)
        keys.append(mapped_key)
    return keys


def _index_aspects_by_key(
    review_aspects: Sequence[Mapping[str, Any]] | None,
) -> Dict[str, List[Dict[str, Any]]]:
    indexed: Dict[str, List[Dict[str, Any]]] = {}
    for row in review_aspects or []:
        if not isinstance(row, Mapping):
            continue
        aspect_key = str(row.get("aspect_key") or "").strip()
        if not aspect_key:
            continue
        indexed.setdefault(aspect_key, []).append(dict(row))
    return indexed


def _from_parameter_result(
    *,
    provider_id: str,
    parameter_key: str,
    base: ParameterReputationScore,
    weight: float = 0.0,
    service_type_id: Optional[str] = None,
) -> CommonParameterScoreResult:
    return CommonParameterScoreResult(
        parameter_key=parameter_key,
        provider_id=str(provider_id or ""),
        score=base.score,
        coverage=base.coverage,
        distinct_review_count=base.distinct_review_count,
        direction=base.direction,
        reputation_score=base.reputation_score,
        mapped_aspect_count=base.mapped_aspect_count,
        scored_aspect_count=base.scored_aspect_count,
        weight=float(weight),
        aspects=dict(base.aspects),
        target=base.target,
        service_type_id=service_type_id,
    )


def score_review_based_parameter(
    *,
    parameter_key: str,
    provider_id: str,
    mapped_aspects: Sequence[str] | None = None,
    review_aspects: Sequence[Mapping[str, Any]] | None = None,
    aspect_evidence: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
    preferences: Any = None,
    request_parameters: Mapping[str, Any] | None = None,
    service_type_id: Optional[str] = None,
    parameter_aspect_map: Mapping[str, Sequence[str]] | None = None,
    applicable_aspect_keys: Optional[Sequence[str]] = None,
    client: Any = None,
    weight: float = 0.0,
    bayesian_k: float = DEFAULT_BAYESIAN_K,
    target_scale: float = DEFAULT_TARGET_SCALE,
) -> CommonParameterScoreResult:
    """
    Score one parameter for one provider from mapped review aspects.

    Returns ``score=null`` (and coverage 0 when no aspects scored) when there
    is no applicable review evidence. Missing evidence for a mapped aspect
    lowers coverage only.
    """
    key = str(parameter_key or "").strip()
    pid = str(provider_id or "")

    aspects = [
        str(item).strip()
        for item in (mapped_aspects or [])
        if str(item).strip()
    ]
    if not aspects:
        aspects = resolve_mapped_aspects_for_parameter(
            parameter_key=key,
            parameter_aspect_map=parameter_aspect_map,
            service_type_id=service_type_id,
            applicable_aspect_keys=applicable_aspect_keys,
            client=client,
        )

    prefs = resolve_parameter_preferences(
        parameter_key=key,
        request_parameters=request_parameters,
        preferences=preferences,
    )

    evidence = (
        aspect_evidence
        if aspect_evidence is not None
        else _index_aspects_by_key(review_aspects)
    )

    base = score_parameter_reputation(
        parameter_key=key,
        mapped_aspects=aspects,
        aspect_evidence=evidence,
        preferences=prefs,
        bayesian_k=bayesian_k,
        target_scale=target_scale,
    )
    return _from_parameter_result(
        provider_id=pid,
        parameter_key=key,
        base=base,
        weight=weight,
        service_type_id=service_type_id,
    )


def score_provider_common_parameters(
    *,
    provider_id: str,
    parameter_keys: Sequence[str],
    parameter_aspect_map: Mapping[str, Sequence[str]],
    review_aspects: Sequence[Mapping[str, Any]] | None = None,
    request_parameters: Mapping[str, Any] | None = None,
    parameter_weights: Sequence[Mapping[str, Any]]
    | Mapping[str, Any]
    | None = None,
    service_type_id: Optional[str] = None,
    bayesian_k: float = DEFAULT_BAYESIAN_K,
    target_scale: float = DEFAULT_TARGET_SCALE,
) -> Dict[str, CommonParameterScoreResult]:
    """Score every eligible common-scorer parameter for one provider."""
    weights = normalize_parameter_weights(parameter_weights)
    results: Dict[str, CommonParameterScoreResult] = {}
    for raw_key in parameter_keys:
        key = str(raw_key or "").strip()
        if not key:
            continue
        mapped = list(parameter_aspect_map.get(key) or [])
        if not mapped:
            continue
        weight = weights.get(key)
        if weight is None:
            lowered = key.casefold()
            weight = next(
                (
                    value
                    for candidate, value in weights.items()
                    if str(candidate).casefold() == lowered
                ),
                0.0,
            )
        results[key] = score_review_based_parameter(
            parameter_key=key,
            provider_id=provider_id,
            mapped_aspects=mapped,
            review_aspects=review_aspects,
            request_parameters=request_parameters,
            service_type_id=service_type_id,
            weight=float(weight or 0.0),
            bayesian_k=bayesian_k,
            target_scale=target_scale,
        )
    return results

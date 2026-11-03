"""
Provider Reputation Calculator.

Builds one job-aware reputation score for matching factor
``provider_reputation_preference``.

Evidence comes from review aspects mapped to the customer's job-related
request parameters (e.g. budget → value_for_money, quality_expectations →
workmanship_quality, timing → punctuality). Soft-skill aspects mapped only
to provider_reputation_preference are not used as the job signal.

Aspects are further filtered by the requested service type via
``parameter_service_taxonomy_mapping``: only general aspects
(``service_taxonomy_id IS NULL``) and aspects explicitly mapped to the
current service are used. Example: for carpentry, quality_expectations
uses workmanship_quality / issue_resolution / cleanliness_after_service,
not software-only aspects such as code_quality.

Per parameter:
  1. Score each mapped aspect (confidence-weighted sentiment)
  2. Equal-weight average of available aspect scores

Across parameters:
  3. Weight-average those parameter scores by context-aware weights
  4. Bayesian-smooth toward a neutral prior using distinct review_ids
  5. Apply direction from provider_reputation_preference

Missing reviews are never treated as negative or as 50. Parameters with
their own dedicated scorers (skills, experience, etc.) are not used here.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

logger = logging.getLogger(__name__)

Direction = str  # maximize | minimize | target | neutral

_VALID_DIRECTIONS = frozenset({"maximize", "minimize", "target", "neutral"})
_SENTIMENT_VALUES: Dict[str, float] = {
    "positive": 1.0,
    "neutral": 0.0,
    "negative": -1.0,
}
# "mixed" and any other label are unusable evidence.

DEFAULT_BAYESIAN_K = 5.0
NEUTRAL_PRIOR = 50.0
DEFAULT_TARGET_SCALE = 25.0

REPUTATION_PARAMETER_KEY = "provider_reputation_preference"

# Direction/importance come from this preference object; its soft-skill aspect
# mappings are not used as reputation evidence.
DIRECTION_SOURCE_PARAMETER_KEY = REPUTATION_PARAMETER_KEY

# Request parameters that must not contribute review evidence to reputation.
# They either have dedicated scorers or are structural / free-text context.
REPUTATION_EVIDENCE_DENYLIST = frozenset(
    {
        "service_type",
        "location",
        "delivery_type",
        "required_skills",
        "preferred_skills",
        "experience_preferences",
        "experience_requirement",
        "customer_priorities",
        "problem_statement",
        "service_description",
        "reference_materials",
        # Dedicated Budget Scorer owns value-for-money / price fit evidence.
        "budget",
        DIRECTION_SOURCE_PARAMETER_KEY,
    }
)


@dataclass(frozen=True)
class AspectScoreDetail:
    aspect_key: str
    score: Optional[float]
    evidence_count: int = 0
    distinct_review_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "score": self.score,
            "evidence_count": self.evidence_count,
            "distinct_review_count": self.distinct_review_count,
        }


@dataclass(frozen=True)
class ParameterReputationScore:
    """One job-parameter contribution inside the overall reputation score."""

    parameter_key: str
    score: Optional[float]
    reputation_score: Optional[float]
    coverage: float
    distinct_review_count: int
    direction: str
    aspects: Dict[str, AspectScoreDetail] = field(default_factory=dict)
    target: Optional[float] = None
    mapped_aspect_count: int = 0
    scored_aspect_count: int = 0
    weight: float = 0.0
    weight_share: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "parameter_key": self.parameter_key,
            "score": self.score,
            "reputation_score": self.reputation_score,
            "coverage": self.coverage,
            "distinct_review_count": self.distinct_review_count,
            "direction": self.direction,
            "target": self.target,
            "mapped_aspect_count": self.mapped_aspect_count,
            "scored_aspect_count": self.scored_aspect_count,
            "weight": self.weight,
            "weight_share": self.weight_share,
            "aspects": {
                key: detail.to_dict() for key, detail in self.aspects.items()
            },
        }


@dataclass(frozen=True)
class ProviderReputationResult:
    """Single aggregated reputation result for one provider."""

    provider_id: str
    score: Optional[float] = None
    reputation_score: Optional[float] = None
    coverage: float = 0.0
    distinct_review_count: int = 0
    direction: str = "maximize"
    parameter_scores: Dict[str, ParameterReputationScore] = field(
        default_factory=dict
    )
    eligible_parameter_count: int = 0
    scored_parameter_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "score": self.score,
            "reputation_score": self.reputation_score,
            "coverage": self.coverage,
            "distinct_review_count": self.distinct_review_count,
            "direction": self.direction,
            "eligible_parameter_count": self.eligible_parameter_count,
            "scored_parameter_count": self.scored_parameter_count,
            "parameter_scores": {
                key: value.to_dict()
                for key, value in self.parameter_scores.items()
            },
        }


def _clamp_score(value: float) -> float:
    return max(0.0, min(100.0, round(value, 4)))


def _unwrap_parameter_value(value: Any) -> Any:
    if isinstance(value, dict) and "value" in value and (
        "status" in value or len(value) <= 3
    ):
        return value.get("value")
    return value


def parse_confidence(raw: Any) -> Optional[float]:
    """Return a usable confidence in (0, 1], else None."""
    if raw is None or isinstance(raw, bool):
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if value <= 0.0 or value > 1.0:
        return None
    return value


def sentiment_value(raw: Any) -> Optional[float]:
    """Map sentiment label to +1 / 0 / -1. Unusable labels return None."""
    if raw is None:
        return None
    key = str(raw).strip().casefold()
    return _SENTIMENT_VALUES.get(key)


def parse_reputation_preferences(raw: Any) -> Dict[str, Any]:
    """
    Normalize provider_reputation_preference into direction/importance/target.
    """
    value = _unwrap_parameter_value(raw)
    if isinstance(value, str):
        importance = value.strip().casefold()
        if importance not in {"low", "medium", "high"}:
            importance = "medium"
        return {
            "direction": "maximize",
            "importance": importance,
            "target": None,
            "min": None,
            "max": None,
        }

    if not isinstance(value, dict):
        return {
            "direction": "maximize",
            "importance": "medium",
            "target": None,
            "min": None,
            "max": None,
        }

    direction = str(value.get("direction") or "maximize").strip().casefold()
    if direction not in _VALID_DIRECTIONS:
        direction = "maximize"

    importance = str(value.get("importance") or "medium").strip().casefold()
    if importance not in {"low", "medium", "high"}:
        importance = "medium"

    target = _parse_optional_float(value.get("target"))
    min_t = _parse_optional_float(
        value.get("min", value.get("min_score", value.get("target_min")))
    )
    max_t = _parse_optional_float(
        value.get("max", value.get("max_score", value.get("target_max")))
    )

    if (
        direction != "target"
        and (target is not None or min_t is not None or max_t is not None)
    ):
        direction = "target"

    return {
        "direction": direction,
        "importance": importance,
        "target": target,
        "min": min_t,
        "max": max_t,
    }


def _parse_optional_float(raw: Any) -> Optional[float]:
    if raw is None or raw == "":
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def apply_preference_direction(
    reputation_score: float,
    *,
    direction: str,
    target: Optional[float] = None,
    min_score: Optional[float] = None,
    max_score: Optional[float] = None,
    target_scale: float = DEFAULT_TARGET_SCALE,
) -> float:
    """Transform smoothed reputation into a direction-adjusted matching score."""
    mode = str(direction or "maximize").strip().casefold()
    if mode not in _VALID_DIRECTIONS:
        mode = "maximize"

    if mode == "minimize":
        return _clamp_score(100.0 - reputation_score)

    if mode == "target":
        scale = target_scale if target_scale and target_scale > 0 else DEFAULT_TARGET_SCALE
        if min_score is not None and max_score is not None:
            if min_score <= reputation_score <= max_score:
                return 100.0
            if reputation_score < min_score:
                distance = min_score - reputation_score
            else:
                distance = reputation_score - max_score
            return _clamp_score(100.0 * math.exp(-((distance / scale) ** 2)))

        if target is None:
            if min_score is not None:
                target = min_score
            elif max_score is not None:
                target = max_score
            else:
                return _clamp_score(reputation_score)
        return _clamp_score(
            100.0
            * math.exp(-(((reputation_score - float(target)) / scale) ** 2))
        )

    return _clamp_score(reputation_score)


def bayesian_smooth(
    parameter_score: float,
    *,
    distinct_review_count: int,
    k: float = DEFAULT_BAYESIAN_K,
    prior: float = NEUTRAL_PRIOR,
) -> float:
    """Shrink Sp toward the neutral prior when review samples are small."""
    n = max(0, int(distinct_review_count))
    strength = float(k)
    if strength < 0:
        strength = DEFAULT_BAYESIAN_K
    if n + strength <= 0:
        return _clamp_score(prior)
    adjusted = (n / (n + strength)) * parameter_score + (
        strength / (n + strength)
    ) * prior
    return _clamp_score(adjusted)


def _usable_evidence_by_review(
    evidence_rows: Sequence[Mapping[str, Any]] | None,
) -> Dict[str, Tuple[float, float]]:
    """Map review_id → (confidence, sentiment_value) for usable evidence only."""
    best_by_review: Dict[str, Tuple[float, float]] = {}
    for row in evidence_rows or []:
        if not isinstance(row, Mapping):
            continue
        review_id = str(row.get("review_id") or "").strip()
        if not review_id:
            continue
        confidence = parse_confidence(row.get("confidence"))
        value = sentiment_value(row.get("sentiment"))
        if confidence is None or value is None:
            continue
        prior = best_by_review.get(review_id)
        if prior is None or confidence > prior[0]:
            best_by_review[review_id] = (confidence, value)
    return best_by_review


def score_review_aspect(
    aspect_key: str,
    evidence_rows: Sequence[Mapping[str, Any]] | None,
) -> AspectScoreDetail:
    """Confidence-weighted aspect score; dedupes by review_id."""
    best_by_review = _usable_evidence_by_review(evidence_rows)
    if not best_by_review:
        return AspectScoreDetail(
            aspect_key=aspect_key,
            score=None,
            evidence_count=0,
            distinct_review_count=0,
        )

    weighted_sum = sum(conf * val for conf, val in best_by_review.values())
    confidence_sum = sum(conf for conf, _ in best_by_review.values())
    if confidence_sum <= 0:
        return AspectScoreDetail(
            aspect_key=aspect_key,
            score=None,
            evidence_count=0,
            distinct_review_count=0,
        )

    score = _clamp_score(50.0 * (1.0 + (weighted_sum / confidence_sum)))
    count = len(best_by_review)
    return AspectScoreDetail(
        aspect_key=aspect_key,
        score=score,
        evidence_count=count,
        distinct_review_count=count,
    )


def _lookup_aspect_rows(
    aspect_key: str,
    aspect_evidence: Mapping[str, Sequence[Mapping[str, Any]]],
) -> Sequence[Mapping[str, Any]]:
    rows = aspect_evidence.get(aspect_key)
    if rows is not None:
        return rows
    lowered = aspect_key.casefold()
    for candidate_key, candidate_rows in aspect_evidence.items():
        if str(candidate_key).casefold() == lowered:
            return candidate_rows
    return []


def score_parameter_aspect_aggregate(
    *,
    parameter_key: str,
    mapped_aspects: Sequence[str],
    aspect_evidence: Mapping[str, Sequence[Mapping[str, Any]]],
) -> ParameterReputationScore:
    """
    Equal-weight average of available mapped aspect scores for one job parameter.

    No preference direction is applied here — direction belongs to the final
    aggregated reputation score only.
    """
    unique_aspects: List[str] = []
    seen: Set[str] = set()
    for raw_key in mapped_aspects or []:
        key = str(raw_key or "").strip()
        if not key:
            continue
        lowered = key.casefold()
        if lowered in seen:
            continue
        seen.add(lowered)
        unique_aspects.append(key)

    if not unique_aspects:
        return ParameterReputationScore(
            parameter_key=parameter_key,
            score=None,
            reputation_score=None,
            coverage=0.0,
            distinct_review_count=0,
            direction="neutral",
            aspects={},
            mapped_aspect_count=0,
            scored_aspect_count=0,
        )

    aspect_details: Dict[str, AspectScoreDetail] = {}
    scored: List[AspectScoreDetail] = []
    contributing_reviews: Set[str] = set()

    for aspect_key in unique_aspects:
        rows = _lookup_aspect_rows(aspect_key, aspect_evidence)
        usable = _usable_evidence_by_review(rows)
        detail = score_review_aspect(aspect_key, rows)
        aspect_details[aspect_key] = detail
        if detail.score is None:
            continue
        scored.append(detail)
        contributing_reviews.update(usable.keys())

    mapped_count = len(unique_aspects)
    scored_count = len(scored)
    coverage = (
        _clamp_score(100.0 * scored_count / mapped_count) if mapped_count else 0.0
    )
    if scored_count == 0:
        return ParameterReputationScore(
            parameter_key=parameter_key,
            score=None,
            reputation_score=None,
            coverage=0.0,
            distinct_review_count=0,
            direction="neutral",
            aspects=aspect_details,
            mapped_aspect_count=mapped_count,
            scored_aspect_count=0,
        )

    aggregated = sum(item.score for item in scored if item.score is not None) / scored_count
    aggregated = _clamp_score(aggregated)
    return ParameterReputationScore(
        parameter_key=parameter_key,
        score=aggregated,
        reputation_score=aggregated,
        coverage=coverage,
        distinct_review_count=len(contributing_reviews),
        direction="neutral",
        aspects=aspect_details,
        mapped_aspect_count=mapped_count,
        scored_aspect_count=scored_count,
    )


# Backwards-compatible name used by older tests/call sites.
def score_parameter_reputation(
    *,
    parameter_key: str,
    mapped_aspects: Sequence[str],
    aspect_evidence: Mapping[str, Sequence[Mapping[str, Any]]],
    preferences: Any = None,
    bayesian_k: float = DEFAULT_BAYESIAN_K,
    target_scale: float = DEFAULT_TARGET_SCALE,
) -> ParameterReputationScore:
    """
    Score one parameter's aspects, optionally applying preferences.

    Prefer ``score_parameter_aspect_aggregate`` for contributions inside the
    job-aware reputation aggregate. This wrapper remains for unit tests of
    aspect math + optional single-parameter direction.
    """
    base = score_parameter_aspect_aggregate(
        parameter_key=parameter_key,
        mapped_aspects=mapped_aspects,
        aspect_evidence=aspect_evidence,
    )
    if base.reputation_score is None:
        prefs = parse_reputation_preferences(preferences)
        return ParameterReputationScore(
            parameter_key=base.parameter_key,
            score=None,
            reputation_score=None,
            coverage=base.coverage,
            distinct_review_count=0,
            direction=str(prefs["direction"]),
            aspects=base.aspects,
            target=prefs.get("target"),
            mapped_aspect_count=base.mapped_aspect_count,
            scored_aspect_count=0,
        )

    prefs = parse_reputation_preferences(preferences)
    smoothed = bayesian_smooth(
        float(base.reputation_score),
        distinct_review_count=base.distinct_review_count,
        k=bayesian_k,
    )
    matching = apply_preference_direction(
        smoothed,
        direction=str(prefs["direction"]),
        target=prefs.get("target"),
        min_score=prefs.get("min"),
        max_score=prefs.get("max"),
        target_scale=target_scale,
    )
    return ParameterReputationScore(
        parameter_key=base.parameter_key,
        score=matching,
        reputation_score=smoothed,
        coverage=base.coverage,
        distinct_review_count=base.distinct_review_count,
        direction=str(prefs["direction"]),
        aspects=base.aspects,
        target=prefs.get("target"),
        mapped_aspect_count=base.mapped_aspect_count,
        scored_aspect_count=base.scored_aspect_count,
    )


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


def normalize_parameter_weights(
    parameter_weights: Sequence[Mapping[str, Any]] | Mapping[str, Any] | None,
) -> Dict[str, float]:
    """Convert weight list/dict into parameter_key → non-negative weight."""
    weights: Dict[str, float] = {}
    if isinstance(parameter_weights, Mapping) and not isinstance(
        parameter_weights, Sequence
    ):
        # Plain dict of key → weight (ignore list-like mappings).
        if all(
            not isinstance(v, (dict, list, tuple))
            for v in parameter_weights.values()
        ):
            for key, raw in parameter_weights.items():
                name = str(key or "").strip()
                value = _parse_optional_float(raw)
                if name and value is not None and value >= 0:
                    weights[name] = float(value)
            return weights

    for item in parameter_weights or []:
        if not isinstance(item, Mapping):
            continue
        key = str(
            item.get("parameter_key") or item.get("key") or ""
        ).strip()
        value = _parse_optional_float(item.get("weight"))
        if not key or value is None or value < 0:
            continue
        weights[key] = float(value)
    return weights


def _weight_for_parameter(
    parameter_key: str,
    weights: Mapping[str, float],
) -> float:
    if parameter_key in weights:
        return float(weights[parameter_key])
    lowered = parameter_key.casefold()
    for key, value in weights.items():
        if str(key).casefold() == lowered:
            return float(value)
    return 1.0  # equal share when the weight agent omitted this key


def score_provider_reputation(
    *,
    provider_id: str,
    parameter_aspect_map: Mapping[str, Sequence[str]],
    review_aspects: Sequence[Mapping[str, Any]] | None,
    reputation_preferences: Any = None,
    parameter_weights: Sequence[Mapping[str, Any]] | Mapping[str, Any] | None = None,
    bayesian_k: float = DEFAULT_BAYESIAN_K,
    target_scale: float = DEFAULT_TARGET_SCALE,
    # Legacy: ignored for aggregation direction (kept for call compatibility)
    parameter_preferences: Optional[Mapping[str, Any]] = None,
) -> ProviderReputationResult:
    """
    Aggregate job-parameter review evidence into one reputation matching score.

    ``parameter_aspect_map`` should list job-related request parameters and
    their active mapped aspects (not soft-skill-only reputation mappings).
    """
    del parameter_preferences  # direction comes only from reputation_preferences

    prefs = parse_reputation_preferences(reputation_preferences)
    direction = str(prefs["direction"])
    weights = normalize_parameter_weights(parameter_weights)
    evidence_by_aspect = _index_aspects_by_key(review_aspects)

    contributions: Dict[str, ParameterReputationScore] = {}
    weighted_sum = 0.0
    weight_total = 0.0
    contributing_reviews: Set[str] = set()
    eligible_count = 0

    for parameter_key, mapped_aspects in (parameter_aspect_map or {}).items():
        key = str(parameter_key or "").strip()
        if not key or not mapped_aspects:
            continue
        eligible_count += 1
        base = score_parameter_aspect_aggregate(
            parameter_key=key,
            mapped_aspects=mapped_aspects,
            aspect_evidence=evidence_by_aspect,
        )
        weight = _weight_for_parameter(key, weights)

        # Collect distinct reviews from usable aspect evidence.
        for aspect_key, detail in base.aspects.items():
            if detail.score is None:
                continue
            rows = _lookup_aspect_rows(aspect_key, evidence_by_aspect)
            contributing_reviews.update(_usable_evidence_by_review(rows).keys())

        if base.reputation_score is None:
            contributions[key] = ParameterReputationScore(
                parameter_key=key,
                score=None,
                reputation_score=None,
                coverage=base.coverage,
                distinct_review_count=0,
                direction=direction,
                aspects=base.aspects,
                mapped_aspect_count=base.mapped_aspect_count,
                scored_aspect_count=0,
                weight=weight,
                weight_share=0.0,
            )
            continue

        weighted_sum += weight * float(base.reputation_score)
        weight_total += weight
        contributions[key] = ParameterReputationScore(
            parameter_key=key,
            score=base.reputation_score,
            reputation_score=base.reputation_score,
            coverage=base.coverage,
            distinct_review_count=base.distinct_review_count,
            direction=direction,
            aspects=base.aspects,
            mapped_aspect_count=base.mapped_aspect_count,
            scored_aspect_count=base.scored_aspect_count,
            weight=weight,
            weight_share=0.0,  # filled below
        )

    scored_count = sum(
        1 for item in contributions.values() if item.reputation_score is not None
    )
    coverage = (
        _clamp_score(100.0 * scored_count / eligible_count) if eligible_count else 0.0
    )

    if scored_count == 0 or weight_total <= 0:
        return ProviderReputationResult(
            provider_id=str(provider_id),
            score=None,
            reputation_score=None,
            coverage=0.0 if scored_count == 0 else coverage,
            distinct_review_count=0,
            direction=direction,
            parameter_scores=contributions,
            eligible_parameter_count=eligible_count,
            scored_parameter_count=scored_count,
        )

    # Fill normalized weight shares for contributing parameters only.
    finalized: Dict[str, ParameterReputationScore] = {}
    for key, item in contributions.items():
        share = (
            (item.weight / weight_total)
            if item.reputation_score is not None and weight_total > 0
            else 0.0
        )
        finalized[key] = ParameterReputationScore(
            parameter_key=item.parameter_key,
            score=item.score,
            reputation_score=item.reputation_score,
            coverage=item.coverage,
            distinct_review_count=item.distinct_review_count,
            direction=item.direction,
            aspects=item.aspects,
            target=item.target,
            mapped_aspect_count=item.mapped_aspect_count,
            scored_aspect_count=item.scored_aspect_count,
            weight=item.weight,
            weight_share=_clamp_score(100.0 * share) / 100.0
            if share
            else 0.0,
        )

    aggregated = weighted_sum / weight_total
    n = len(contributing_reviews)
    smoothed = bayesian_smooth(
        aggregated,
        distinct_review_count=n,
        k=bayesian_k,
        prior=NEUTRAL_PRIOR,
    )
    matching = apply_preference_direction(
        smoothed,
        direction=direction,
        target=prefs.get("target"),
        min_score=prefs.get("min"),
        max_score=prefs.get("max"),
        target_scale=target_scale,
    )

    return ProviderReputationResult(
        provider_id=str(provider_id),
        score=matching,
        reputation_score=smoothed,
        coverage=coverage,
        distinct_review_count=n,
        direction=direction,
        parameter_scores=finalized,
        eligible_parameter_count=eligible_count,
        scored_parameter_count=scored_count,
    )


def resolve_reputation_parameter_keys(
    request_parameters: Mapping[str, Any] | None,
    parameter_aspect_map: Mapping[str, Sequence[str]] | None,
) -> List[str]:
    """
    Job-related request parameters that contribute review evidence to reputation.

    Includes every request key that has active mapped aspects, except the
    denylist (dedicated scorers, structural fields, and the soft-skill
    provider_reputation_preference mapping itself).
    """
    params = request_parameters if isinstance(request_parameters, Mapping) else {}
    mapping = parameter_aspect_map if isinstance(parameter_aspect_map, Mapping) else {}
    deny = {key.casefold() for key in REPUTATION_EVIDENCE_DENYLIST}
    keys: List[str] = []
    seen: Set[str] = set()

    for raw_key in params.keys():
        key = str(raw_key or "").strip()
        if not key:
            continue
        lowered = key.casefold()
        if lowered in seen or lowered in deny:
            continue
        aspects = mapping.get(key)
        matched_key = key
        if aspects is None:
            matched = next(
                (
                    candidate
                    for candidate in mapping
                    if str(candidate).casefold() == lowered
                ),
                None,
            )
            if matched is None:
                continue
            matched_key = str(matched)
            aspects = mapping.get(matched_key)
        if aspects:
            seen.add(lowered)
            keys.append(matched_key)
    return keys


def filter_active_mappings(
    mapping_rows: Sequence[Mapping[str, Any]] | None,
    *,
    active_parameter_keys: Optional[Iterable[str]] = None,
) -> Dict[str, List[str]]:
    """Build parameter_key → [aspect_key, ...] from active mapping rows."""
    active_set: Optional[Set[str]] = None
    if active_parameter_keys is not None:
        active_set = {
            str(key).strip()
            for key in active_parameter_keys
            if str(key).strip()
        }
        active_lower = {key.casefold(): key for key in active_set}
    else:
        active_lower = {}

    result: Dict[str, List[str]] = {}
    seen_pairs: Set[Tuple[str, str]] = set()

    for row in mapping_rows or []:
        if not isinstance(row, Mapping):
            continue
        if "is_active" in row and row.get("is_active") is False:
            continue
        aspect_key = str(row.get("aspect_key") or "").strip()
        parameter_key = str(row.get("parameter_key") or "").strip()
        if not aspect_key or not parameter_key:
            continue

        if active_set is not None:
            aspect_canon = active_lower.get(aspect_key.casefold())
            param_canon = active_lower.get(parameter_key.casefold())
            if aspect_canon is None or param_canon is None:
                continue
            aspect_key = aspect_canon
            parameter_key = param_canon

        pair = (parameter_key.casefold(), aspect_key.casefold())
        if pair in seen_pairs:
            continue
        seen_pairs.add(pair)
        result.setdefault(parameter_key, []).append(aspect_key)

    return result


def filter_mappings_for_service(
    parameter_aspect_map: Mapping[str, Sequence[str]] | None,
    *,
    applicable_aspect_keys: Optional[Iterable[str]] = None,
) -> Dict[str, List[str]]:
    """
    Keep only aspects applicable to the current service type.

    ``applicable_aspect_keys`` should contain parameter keys that are either
    general (``service_taxonomy_id`` null) or explicitly mapped to the
    requested service in ``parameter_service_taxonomy_mapping``.

    When ``applicable_aspect_keys`` is None, the map is returned unchanged
    (no service filter). Aspects with no taxonomy mapping are excluded when
    a filter set is provided.
    """
    source = parameter_aspect_map if isinstance(parameter_aspect_map, Mapping) else {}
    if applicable_aspect_keys is None:
        return {str(k): list(v) for k, v in source.items()}

    allowed_lower = {
        str(key).strip().casefold()
        for key in applicable_aspect_keys
        if str(key).strip()
    }
    filtered: Dict[str, List[str]] = {}
    for raw_parameter, aspects in source.items():
        parameter_key = str(raw_parameter or "").strip()
        if not parameter_key:
            continue
        kept: List[str] = []
        seen: Set[str] = set()
        for raw_aspect in aspects or []:
            aspect_key = str(raw_aspect or "").strip()
            if not aspect_key:
                continue
            lowered = aspect_key.casefold()
            if lowered not in allowed_lower or lowered in seen:
                continue
            seen.add(lowered)
            kept.append(aspect_key)
        if kept:
            filtered[parameter_key] = kept
    return filtered


def load_service_applicable_aspect_keys(
    client: Any,
    service_taxonomy_id: Optional[str],
) -> Optional[Set[str]]:
    """
    Load aspect/parameter keys applicable to ``service_taxonomy_id``.

    Returns None when no service id is given or the lookup fails (caller
    should skip service filtering). Returns a set (possibly empty) on
    success: keys with a null taxonomy mapping (general) plus keys mapped
    specifically to this service.
    """
    service_id = str(service_taxonomy_id or "").strip()
    if not service_id:
        return None

    try:
        general_response = (
            client.table("parameter_service_taxonomy_mapping")
            .select("parameter_key")
            .is_("service_taxonomy_id", "null")
            .execute()
        )
        specific_response = (
            client.table("parameter_service_taxonomy_mapping")
            .select("parameter_key")
            .eq("service_taxonomy_id", service_id)
            .execute()
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "Failed to load parameter_service_taxonomy_mapping for "
            "service_taxonomy_id=%s: %s",
            service_id,
            exc,
        )
        return None

    keys: Set[str] = set()
    for rows in (
        getattr(general_response, "data", None) or [],
        getattr(specific_response, "data", None) or [],
    ):
        for row in rows:
            if not isinstance(row, Mapping):
                continue
            key = str(row.get("parameter_key") or "").strip()
            if key:
                keys.add(key)
    return keys


def load_active_parameter_aspect_mappings(
    client: Any,
    *,
    parameter_keys: Optional[Sequence[str]] = None,
    service_taxonomy_id: Optional[str] = None,
    applicable_aspect_keys: Optional[Iterable[str]] = None,
) -> Dict[str, List[str]]:
    """
    Load active parameter↔aspect mappings from Supabase.

    When ``service_taxonomy_id`` is set (or ``applicable_aspect_keys`` is
    provided), aspect keys are filtered to those related to that service
    (general + service-specific mappings).
    """
    try:
        param_response = (
            client.table("parameter_keys")
            .select("parameter_key, is_active")
            .eq("is_active", True)
            .execute()
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to load active parameter_keys: %s", exc)
        return {}

    active_keys = [
        str(row.get("parameter_key") or "").strip()
        for row in (getattr(param_response, "data", None) or [])
        if str(row.get("parameter_key") or "").strip()
    ]

    try:
        query = (
            client.table("parameter_review_aspect_mapping")
            .select("aspect_key, parameter_key, is_active")
            .eq("is_active", True)
        )
        if parameter_keys:
            query = query.in_("parameter_key", list(parameter_keys))
        mapping_response = query.execute()
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "Failed to load parameter_review_aspect_mapping: %s", exc
        )
        return {}

    mappings = filter_active_mappings(
        getattr(mapping_response, "data", None) or [],
        active_parameter_keys=active_keys,
    )

    applicable: Optional[Iterable[str]] = applicable_aspect_keys
    if applicable is None and service_taxonomy_id:
        applicable = load_service_applicable_aspect_keys(
            client, service_taxonomy_id
        )
    if applicable is not None:
        mappings = filter_mappings_for_service(
            mappings, applicable_aspect_keys=applicable
        )
    return mappings


def load_provider_review_aspects(
    client: Any,
    provider_ids: Sequence[str],
) -> Dict[str, List[Dict[str, Any]]]:
    """Load structured review aspects keyed by provider_id."""
    ids = [str(pid).strip() for pid in provider_ids if str(pid).strip()]
    if not ids:
        return {}

    try:
        reviews_response = (
            client.table("provider_reviews")
            .select("id, provider_id")
            .in_("provider_id", ids)
            .execute()
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to load provider_reviews: %s", exc)
        return {}

    review_to_provider: Dict[str, str] = {}
    for row in getattr(reviews_response, "data", None) or []:
        review_id = str(row.get("id") or "").strip()
        provider_id = str(row.get("provider_id") or "").strip()
        if review_id and provider_id:
            review_to_provider[review_id] = provider_id

    if not review_to_provider:
        return {pid: [] for pid in ids}

    try:
        aspects_response = (
            client.table("provider_review_aspects")
            .select(
                "id, review_id, aspect_key, aspect_value, sentiment, confidence"
            )
            .in_("review_id", list(review_to_provider.keys()))
            .execute()
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to load provider_review_aspects: %s", exc)
        return {pid: [] for pid in ids}

    by_provider: Dict[str, List[Dict[str, Any]]] = {pid: [] for pid in ids}
    for row in getattr(aspects_response, "data", None) or []:
        if not isinstance(row, dict):
            continue
        review_id = str(row.get("review_id") or "").strip()
        provider_id = review_to_provider.get(review_id)
        if not provider_id:
            continue
        by_provider.setdefault(provider_id, []).append(dict(row))
    return by_provider

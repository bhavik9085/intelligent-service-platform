"""
Final Matching Score Calculator.

Combines generated context-aware parameter weights with per-provider scorer
outputs:

    final_score = SUM(weight × score) / 100
    confidence  = (SUM(weights with valid scores) / SUM(all applicable weights)) × 100

Missing / unavailable scores contribute 0 to the weighted sum but are tracked
separately from genuine zero scores and do not count as "valid" for confidence.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from Algorithm.matching_scores.reputation_score import normalize_parameter_weights

STATUS_VALID = "valid"
STATUS_ZERO = "zero"
STATUS_MISSING = "missing"
STATUS_NO_WEIGHTS = "no_valid_weights"


@dataclass(frozen=True)
class ParameterScoreContribution:
    """One weighted parameter's contribution to the final matching score."""

    parameter_key: str
    weight: float
    score: Optional[float]
    score_status: str
    effective_score: float
    weighted_contribution: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "parameter_key": self.parameter_key,
            "weight": self.weight,
            "score": self.score,
            "score_status": self.score_status,
            "effective_score": self.effective_score,
            "weighted_contribution": self.weighted_contribution,
        }


@dataclass(frozen=True)
class FinalMatchingScoreResult:
    """Aggregated final score and confidence for one provider."""

    provider_id: str
    final_score: Optional[float]
    confidence: Optional[float]
    status: str
    applicable_weight_total: float = 0.0
    valid_weight_total: float = 0.0
    missing_weight_total: float = 0.0
    contributions: List[ParameterScoreContribution] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "final_score": self.final_score,
            "confidence": self.confidence,
            "status": self.status,
            "applicable_weight_total": self.applicable_weight_total,
            "valid_weight_total": self.valid_weight_total,
            "missing_weight_total": self.missing_weight_total,
            "contributions": [item.to_dict() for item in self.contributions],
        }


def validate_score(raw: Any) -> Tuple[Optional[float], str]:
    """
    Validate a scorer output.

    Returns (score, status) where status is valid | zero | missing.
    Actual 0.0 is kept distinct from missing/unavailable values.
    """
    if raw is None or isinstance(raw, bool):
        return None, STATUS_MISSING
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None, STATUS_MISSING
    if not math.isfinite(value) or value < 0.0 or value > 100.0:
        return None, STATUS_MISSING
    if value == 0.0:
        return 0.0, STATUS_ZERO
    return value, STATUS_VALID


def extract_parameter_score(
    candidate: Mapping[str, Any],
    parameter_key: str,
) -> Any:
    """
    Map a generated weight key to the corresponding scorer output on a candidate.

    Dedicated scorers are checked first; remaining keys use common / reputation
    per-parameter review scores.
    """
    key = str(parameter_key or "").strip()
    if not key:
        return None
    lowered = key.casefold()

    dedicated = {
        "location": ("location_score",),
        "timing": ("availability_score",),
        "budget": ("price_compatibility_score",),
        "required_skills": ("required_skills_score",),
        "preferred_skills": ("preferred_skills_score",),
        "experience_preferences": ("experience_score",),
        "experience_requirement": ("experience_score",),
        "provider_reputation_preference": (
            "reputation_score",
            "provider_reputation_score",
        ),
    }
    for candidate_key, fields in dedicated.items():
        if candidate_key.casefold() != lowered:
            continue
        for field_name in fields:
            if field_name in candidate:
                return candidate.get(field_name)
        return None

    for bag_name in (
        "common_parameter_scores",
        "common_parameter_score_breakdown",
        "reputation_parameter_scores",
    ):
        bag = candidate.get(bag_name)
        if not isinstance(bag, Mapping):
            continue
        if key in bag and isinstance(bag.get(key), Mapping):
            return bag[key].get("score")
        for nested_key, payload in bag.items():
            if str(nested_key).casefold() != lowered:
                continue
            if isinstance(payload, Mapping):
                return payload.get("score")
            return payload

    return None


def calculate_final_matching_score(
    *,
    provider_id: str,
    candidate: Mapping[str, Any],
    parameter_weights: Sequence[Mapping[str, Any]] | Mapping[str, Any] | None,
) -> FinalMatchingScoreResult:
    """
    Compute final_score and confidence for one provider from generated weights.
    """
    pid = str(provider_id or candidate.get("provider_id") or "")
    weights = normalize_parameter_weights(parameter_weights)

    # Preserve generated order when weights were a list; else sort for determinism.
    if isinstance(parameter_weights, Sequence) and not isinstance(
        parameter_weights, (str, bytes)
    ):
        ordered_keys: List[str] = []
        seen = set()
        for item in parameter_weights:
            if not isinstance(item, Mapping):
                continue
            key = str(
                item.get("parameter_key") or item.get("key") or ""
            ).strip()
            if not key or key.casefold() in seen:
                continue
            if key not in weights:
                # Invalid / negative weight entries are excluded.
                continue
            seen.add(key.casefold())
            ordered_keys.append(key)
        # Include any remaining normalized keys (e.g. dict input leftovers).
        for key in weights:
            if key.casefold() not in seen:
                ordered_keys.append(key)
                seen.add(key.casefold())
    else:
        ordered_keys = sorted(weights.keys())

    if not ordered_keys:
        return FinalMatchingScoreResult(
            provider_id=pid,
            final_score=None,
            confidence=None,
            status=STATUS_NO_WEIGHTS,
        )

    contributions: List[ParameterScoreContribution] = []
    weighted_sum = 0.0
    applicable_weight_total = 0.0
    valid_weight_total = 0.0
    missing_weight_total = 0.0

    for key in ordered_keys:
        weight = float(weights[key])
        # Generated weight of 0 is still applicable but contributes nothing.
        applicable_weight_total += weight
        raw_score = extract_parameter_score(candidate, key)
        score, score_status = validate_score(raw_score)
        effective = 0.0 if score is None else float(score)
        contribution = weight * effective
        weighted_sum += contribution

        if score_status == STATUS_MISSING:
            missing_weight_total += weight
        else:
            # valid and zero both count as available evidence for confidence.
            valid_weight_total += weight

        contributions.append(
            ParameterScoreContribution(
                parameter_key=key,
                weight=weight,
                score=score,
                score_status=score_status,
                effective_score=effective,
                weighted_contribution=round(contribution, 4),
            )
        )

    if applicable_weight_total <= 0:
        return FinalMatchingScoreResult(
            provider_id=pid,
            final_score=None,
            confidence=None,
            status=STATUS_NO_WEIGHTS,
            applicable_weight_total=0.0,
            valid_weight_total=0.0,
            missing_weight_total=0.0,
            contributions=contributions,
        )

    final_score = round(weighted_sum / 100.0, 4)
    confidence = round(
        (valid_weight_total / applicable_weight_total) * 100.0, 4
    )
    # Clamp to [0, 100] for safety (weights normally sum to 100).
    final_score = max(0.0, min(100.0, final_score))
    confidence = max(0.0, min(100.0, confidence))

    return FinalMatchingScoreResult(
        provider_id=pid,
        final_score=final_score,
        confidence=confidence,
        status="calculated",
        applicable_weight_total=round(applicable_weight_total, 4),
        valid_weight_total=round(valid_weight_total, 4),
        missing_weight_total=round(missing_weight_total, 4),
        contributions=contributions,
    )


def attach_final_matching_scores(
    candidates: Sequence[Mapping[str, Any]],
    parameter_weights: Sequence[Mapping[str, Any]] | Mapping[str, Any] | None,
) -> List[Dict[str, Any]]:
    """
    Attach final_score / confidence / breakdown to shallow candidate copies.

    Does not persist results or mutate the input list items in place.
    """
    enriched: List[Dict[str, Any]] = []
    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            continue
        payload = dict(candidate)
        result = calculate_final_matching_score(
            provider_id=str(payload.get("provider_id") or ""),
            candidate=payload,
            parameter_weights=parameter_weights,
        )
        breakdown = result.to_dict()
        payload["final_score"] = result.final_score
        payload["matching_confidence"] = result.confidence
        payload["final_score_status"] = result.status
        payload["final_score_breakdown"] = breakdown
        enriched.append(payload)
    return enriched

"""
Budget Scorer.

Keeps two separate scores that must not be conflated:

1. ``price_compatibility_score``
   Compatibility between the customer's budget level and the provider's
   selected preferred budget levels (low / medium / high / all).
   Scored immediately from profile preferences — no quotation required.

2. ``value_for_money_score``
   Whether previous customers considered the provider's service worth its
   price. Calculated from ``value_for_money`` review aspects when evidence
   exists; otherwise ``no_evidence``.

Both scores are independent. Missing review evidence does not block
preference-based price compatibility, and vice versa.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence

from Algorithm.matching_scores.reputation_score import (
    AspectScoreDetail,
    score_review_aspect,
)

VALUE_FOR_MONEY_ASPECT_KEY = "value_for_money"

STATUS_SCORED = "scored"
STATUS_NO_EVIDENCE = "no_evidence"
STATUS_NOT_APPLICABLE = "not_applicable"
STATUS_MISSING_CUSTOMER_BUDGET = "missing_customer_budget"
STATUS_MISSING_PROVIDER_PREFERENCE = "missing_provider_preference"

_BUDGET_LEVELS = ("low", "medium", "high")
_LEVEL_INDEX = {"low": 0, "medium": 1, "high": 2}


@dataclass(frozen=True)
class BudgetScoreResult:
    """Budget-factor scores for one provider."""

    provider_id: str
    value_for_money_score: Optional[float] = None
    value_for_money_status: str = STATUS_NO_EVIDENCE
    value_for_money_evidence_count: int = 0
    value_for_money_distinct_review_count: int = 0
    price_compatibility_score: Optional[float] = None
    price_compatibility_status: str = STATUS_NOT_APPLICABLE
    customer_budget_level: Optional[str] = None
    preferred_budget_levels: List[str] = field(default_factory=list)
    aspect_detail: Optional[AspectScoreDetail] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "value_for_money_score": self.value_for_money_score,
            "value_for_money_status": self.value_for_money_status,
            "value_for_money_evidence_count": self.value_for_money_evidence_count,
            "value_for_money_distinct_review_count": (
                self.value_for_money_distinct_review_count
            ),
            "price_compatibility_score": self.price_compatibility_score,
            "price_compatibility_status": self.price_compatibility_status,
            "customer_budget_level": self.customer_budget_level,
            "preferred_budget_levels": list(self.preferred_budget_levels),
            "aspect_detail": (
                self.aspect_detail.to_dict() if self.aspect_detail else None
            ),
        }


def normalize_budget_level(raw: Any) -> Optional[str]:
    """Normalize a customer/provider budget label to low|medium|high."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, Mapping):
        # Nested preference objects are not a budget level.
        raw = raw.get("value", raw.get("level", raw.get("budget")))
    text = str(raw or "").strip().casefold()
    aliases = {
        "low": "low",
        "medium": "medium",
        "mid": "medium",
        "high": "high",
    }
    return aliases.get(text)


def normalize_budget_levels(raw: Any) -> List[str]:
    """Normalize a list/set of preferred budget levels."""
    if raw is None:
        return []
    if isinstance(raw, str):
        values = [part.strip() for part in raw.strip("{}").split(",") if part.strip()]
    elif isinstance(raw, (list, tuple, set)):
        values = list(raw)
    else:
        return []

    seen = {
        level
        for item in values
        for level in [normalize_budget_level(item)]
        if level is not None
    }
    return [level for level in _BUDGET_LEVELS if level in seen]


def _clamp_score(value: float) -> float:
    return max(0.0, min(100.0, round(value, 4)))


def _lookup_aspect_rows(
    aspect_key: str,
    aspect_evidence: Mapping[str, Sequence[Mapping[str, Any]]] | None,
) -> Sequence[Mapping[str, Any]]:
    if not aspect_evidence:
        return []
    rows = aspect_evidence.get(aspect_key)
    if rows is not None:
        return rows
    lowered = aspect_key.casefold()
    for candidate_key, candidate_rows in aspect_evidence.items():
        if str(candidate_key).casefold() == lowered:
            return candidate_rows
    return []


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


def score_price_compatibility(
    *,
    customer_budget_level: Any = None,
    preferred_budget_levels: Any = None,
) -> tuple[Optional[float], str]:
    """
    Score customer budget level against provider preferred budget levels.

    Exact inclusion → 100.
    One-step ordinal mismatch (e.g. low↔medium) → 50.
    Two-step mismatch (low↔high) → 0.
    Selecting all three provider levels is always an exact match.
    """
    customer = normalize_budget_level(customer_budget_level)
    preferred = normalize_budget_levels(preferred_budget_levels)

    if customer is None:
        return None, STATUS_MISSING_CUSTOMER_BUDGET
    if not preferred:
        return None, STATUS_MISSING_PROVIDER_PREFERENCE
    if customer in preferred:
        return 100.0, STATUS_SCORED

    customer_idx = _LEVEL_INDEX[customer]
    min_distance = min(
        abs(customer_idx - _LEVEL_INDEX[level]) for level in preferred
    )
    # Max ordinal span across low/medium/high is 2.
    score = _clamp_score(100.0 * (1.0 - (min_distance / 2.0)))
    return score, STATUS_SCORED


def score_value_for_money(
    review_aspects: Sequence[Mapping[str, Any]] | None = None,
    *,
    aspect_evidence: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
) -> AspectScoreDetail:
    """Confidence-weighted value_for_money aspect score from review evidence."""
    evidence = aspect_evidence
    if evidence is None:
        evidence = _index_aspects_by_key(review_aspects)
    rows = _lookup_aspect_rows(VALUE_FOR_MONEY_ASPECT_KEY, evidence)
    return score_review_aspect(VALUE_FOR_MONEY_ASPECT_KEY, rows)


def score_provider_budget(
    *,
    provider_id: str,
    review_aspects: Sequence[Mapping[str, Any]] | None = None,
    aspect_evidence: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
    customer_budget_level: Any = None,
    preferred_budget_levels: Any = None,
) -> BudgetScoreResult:
    """
    Compute the two budget-factor scores for one provider.

    ``value_for_money_score`` uses review evidence when available.
    ``price_compatibility_score`` uses provider preferred budget levels
    against the customer's budget level.
    """
    customer = normalize_budget_level(customer_budget_level)
    preferred = normalize_budget_levels(preferred_budget_levels)

    vfm = score_value_for_money(
        review_aspects, aspect_evidence=aspect_evidence
    )
    price_score, price_status = score_price_compatibility(
        customer_budget_level=customer,
        preferred_budget_levels=preferred,
    )

    if vfm.score is None:
        vfm_status = STATUS_NO_EVIDENCE
    else:
        vfm_status = STATUS_SCORED

    return BudgetScoreResult(
        provider_id=str(provider_id),
        value_for_money_score=vfm.score,
        value_for_money_status=vfm_status,
        value_for_money_evidence_count=vfm.evidence_count,
        value_for_money_distinct_review_count=vfm.distinct_review_count,
        price_compatibility_score=price_score,
        price_compatibility_status=price_status,
        customer_budget_level=customer,
        preferred_budget_levels=preferred,
        aspect_detail=vfm,
    )

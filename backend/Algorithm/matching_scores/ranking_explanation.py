"""
Provider Ranking and Matching Explanation Service.

Ranks eligible providers by final_score / evidence coverage / provider_id and
builds deterministic, template-based explanations from existing scorer outputs
and generated weights. Does not recalculate provider scores or persist results.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from Algorithm.matching_scores.final_matching_score import STATUS_MISSING
from Algorithm.matching_scores.reputation_score import normalize_parameter_weights

BREAKDOWN_SCORED = "scored"
BREAKDOWN_MISSING = "missing_evidence"

MAX_HIGHLIGHTS = 3
MAX_COMPARE_FACTORS = 3
MATERIAL_DIFF = 0.05  # ignore tiny contribution differences

# Human-readable labels for deterministic explanation templates.
_PARAMETER_LABELS: Dict[str, str] = {
    "location": "location",
    "timing": "availability / timing",
    "budget": "budget fit",
    "required_skills": "required skills",
    "preferred_skills": "preferred skills",
    "experience_preferences": "experience",
    "experience_requirement": "experience",
    "provider_reputation_preference": "reputation",
    "quality_expectations": "quality expectations",
}


@dataclass(frozen=True)
class ParameterBreakdownItem:
    parameter_key: str
    parameter_name: str
    score: Optional[float]
    weight: float
    weighted_contribution: float
    score_reduction: float
    scoring_status: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "parameter_key": self.parameter_key,
            "parameter_name": self.parameter_name,
            "score": self.score,
            "weight": self.weight,
            "weighted_contribution": self.weighted_contribution,
            "score_reduction": self.score_reduction,
            "scoring_status": self.scoring_status,
        }


@dataclass(frozen=True)
class ParameterImpact:
    """One influential contribution or reduction used in compact explanations."""

    parameter_key: str
    parameter_name: str
    score: Optional[float]
    weight: float
    weighted_contribution: float
    score_reduction: float
    scoring_status: str
    kind: str  # positive_contribution | score_reduction | missing_evidence

    def to_dict(self) -> Dict[str, Any]:
        return {
            "parameter_key": self.parameter_key,
            "parameter_name": self.parameter_name,
            "score": self.score,
            "weight": self.weight,
            "weighted_contribution": self.weighted_contribution,
            "score_reduction": self.score_reduction,
            "scoring_status": self.scoring_status,
            "kind": self.kind,
        }


@dataclass(frozen=True)
class JobMatchingPriority:
    parameter_key: str
    parameter_name: str
    weight: float
    reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "parameter_key": self.parameter_key,
            "parameter_name": self.parameter_name,
            "weight": self.weight,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class ProviderRankingExplanation:
    provider_id: str
    final_score: Optional[float]
    evidence_coverage: Optional[float]
    rank: int
    parameter_breakdown: List[ParameterBreakdownItem] = field(default_factory=list)
    strongest_contributions: List[ParameterImpact] = field(default_factory=list)
    largest_reductions: List[ParameterImpact] = field(default_factory=list)
    summary: str = ""
    ranking_reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "final_score": self.final_score,
            "evidence_coverage": self.evidence_coverage,
            # Backward-compatible alias (same value; not statistical confidence).
            "confidence": self.evidence_coverage,
            "rank": self.rank,
            "parameter_breakdown": [
                item.to_dict() for item in self.parameter_breakdown
            ],
            "strongest_contributions": [
                item.to_dict() for item in self.strongest_contributions
            ],
            "largest_reductions": [
                item.to_dict() for item in self.largest_reductions
            ],
            # Compatibility aliases for older UI fields.
            "key_strengths": [
                item.to_dict() for item in self.strongest_contributions
            ],
            "key_weaknesses": [
                item.to_dict()
                for item in self.largest_reductions
                if item.scoring_status == BREAKDOWN_SCORED
            ],
            "missing_evidence": [
                item.to_dict()
                for item in self.largest_reductions
                if item.scoring_status == BREAKDOWN_MISSING
            ],
            "summary": self.summary,
            "ranking_reason": self.ranking_reason,
        }


def parameter_display_name(parameter_key: str) -> str:
    key = str(parameter_key or "").strip()
    if not key:
        return "parameter"
    return _PARAMETER_LABELS.get(key, key.replace("_", " "))


def _as_optional_float(raw: Any) -> Optional[float]:
    if raw is None or isinstance(raw, bool):
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def _contribution_rows(candidate: Mapping[str, Any]) -> List[Dict[str, Any]]:
    breakdown = candidate.get("final_score_breakdown")
    if isinstance(breakdown, Mapping):
        rows = breakdown.get("contributions")
        if isinstance(rows, list):
            return [dict(row) for row in rows if isinstance(row, Mapping)]
    return []


def build_job_matching_priorities(
    parameter_weights: Sequence[Mapping[str, Any]] | Mapping[str, Any] | None,
) -> List[Dict[str, Any]]:
    """
    Job-level priorities from generated weights only, sorted by weight desc.

    Shown once above the provider list — not repeated inside provider cards.
    """
    weights = normalize_parameter_weights(parameter_weights)
    reasons: Dict[str, Optional[str]] = {}
    if isinstance(parameter_weights, Sequence) and not isinstance(
        parameter_weights, (str, bytes)
    ):
        for item in parameter_weights:
            if not isinstance(item, Mapping):
                continue
            key = str(
                item.get("parameter_key") or item.get("key") or ""
            ).strip()
            if not key:
                continue
            reason = item.get("reason")
            reasons[key] = str(reason).strip() if reason not in (None, "") else None

    ordered = sorted(
        weights.items(),
        key=lambda pair: (-float(pair[1]), str(pair[0])),
    )
    return [
        JobMatchingPriority(
            parameter_key=key,
            parameter_name=parameter_display_name(key),
            weight=float(weight),
            reason=reasons.get(key),
        ).to_dict()
        for key, weight in ordered
        if float(weight) > 0
    ]


def build_parameter_breakdown(
    candidate: Mapping[str, Any],
) -> List[ParameterBreakdownItem]:
    """
    Adapt existing final-score contributions into the ranking breakdown shape.

    weighted_contribution = weight × score / 100
    score_reduction = weight - weighted_contribution
    """
    items: List[ParameterBreakdownItem] = []
    for row in _contribution_rows(candidate):
        key = str(row.get("parameter_key") or "").strip()
        if not key:
            continue
        weight = _as_optional_float(row.get("weight"))
        if weight is None or weight < 0:
            continue
        raw_status = str(row.get("score_status") or "").strip().casefold()
        score = _as_optional_float(row.get("score"))
        if raw_status == STATUS_MISSING or score is None:
            scoring_status = BREAKDOWN_MISSING
            contribution = 0.0
            score_out: Optional[float] = None
        else:
            scoring_status = BREAKDOWN_SCORED
            score_out = float(score)
            contribution = round((weight * score_out) / 100.0, 4)
        reduction = round(float(weight) - contribution, 4)
        items.append(
            ParameterBreakdownItem(
                parameter_key=key,
                parameter_name=parameter_display_name(key),
                score=score_out,
                weight=float(weight),
                weighted_contribution=contribution,
                score_reduction=reduction,
                scoring_status=scoring_status,
            )
        )
    return items


def _to_impact(item: ParameterBreakdownItem, kind: str) -> ParameterImpact:
    return ParameterImpact(
        parameter_key=item.parameter_key,
        parameter_name=item.parameter_name,
        score=item.score,
        weight=item.weight,
        weighted_contribution=item.weighted_contribution,
        score_reduction=item.score_reduction,
        scoring_status=item.scoring_status,
        kind=kind,
    )


def identify_score_impacts(
    breakdown: Sequence[ParameterBreakdownItem],
    *,
    max_items: int = MAX_HIGHLIGHTS,
) -> Tuple[List[ParameterImpact], List[ParameterImpact]]:
    """
    Strongest positive contributions and largest score reductions by impact.

    Missing evidence appears only under reductions (never as poor performance).
    """
    applicable = [item for item in breakdown if item.weight > 0]
    strongest = sorted(
        [
            item
            for item in applicable
            if item.scoring_status == BREAKDOWN_SCORED
            and item.weighted_contribution > 0
        ],
        key=lambda item: (
            -item.weighted_contribution,
            -item.weight,
            item.parameter_key,
        ),
    )[:max_items]

    reductions = sorted(
        [item for item in applicable if item.score_reduction > MATERIAL_DIFF],
        key=lambda item: (
            -item.score_reduction,
            -item.weight,
            item.parameter_key,
        ),
    )[:max_items]

    return (
        [_to_impact(item, "positive_contribution") for item in strongest],
        [
            _to_impact(
                item,
                "missing_evidence"
                if item.scoring_status == BREAKDOWN_MISSING
                else "score_reduction",
            )
            for item in reductions
        ],
    )


# Backward-compatible name used by older tests.
def identify_strengths_weaknesses_missing(
    breakdown: Sequence[ParameterBreakdownItem],
    *,
    max_items: int = MAX_HIGHLIGHTS,
) -> Tuple[List[ParameterImpact], List[ParameterImpact], List[ParameterImpact]]:
    strongest, reductions = identify_score_impacts(
        breakdown, max_items=max_items
    )
    weaknesses = [
        item for item in reductions if item.scoring_status == BREAKDOWN_SCORED
    ]
    missing = [
        item for item in reductions if item.scoring_status == BREAKDOWN_MISSING
    ]
    return strongest, weaknesses, missing


def _join_phrases(parts: Sequence[str]) -> str:
    cleaned = [part for part in parts if part]
    if not cleaned:
        return ""
    if len(cleaned) == 1:
        return cleaned[0]
    if len(cleaned) == 2:
        return f"{cleaned[0]} and {cleaned[1]}"
    return ", ".join(cleaned[:-1]) + f", and {cleaned[-1]}"


def _format_contribution(item: ParameterImpact) -> str:
    return (
        f"{item.parameter_name} (+{item.weighted_contribution:.1f} pts, "
        f"score {item.score:.0f})"
        if item.score is not None
        else f"{item.parameter_name} (+{item.weighted_contribution:.1f} pts)"
    )


def _format_reduction(item: ParameterImpact) -> str:
    if item.scoring_status == BREAKDOWN_MISSING:
        return (
            f"{item.parameter_name} (−{item.score_reduction:.1f} pts, "
            "missing evidence)"
        )
    if item.score is not None:
        return (
            f"{item.parameter_name} (−{item.score_reduction:.1f} pts, "
            f"score {item.score:.0f})"
        )
    return f"{item.parameter_name} (−{item.score_reduction:.1f} pts)"


def build_matching_summary(
    *,
    final_score: Optional[float],
    evidence_coverage: Optional[float],
    strongest: Sequence[ParameterImpact],
    reductions: Sequence[ParameterImpact],
) -> str:
    """Compact provider suitability summary — no job-priority repetition."""
    if final_score is None:
        return (
            "A final matching score could not be calculated because no valid "
            "generated parameter weights were available for this request."
        )

    coverage_text = (
        f"{evidence_coverage:.0f}% evidence coverage"
        if evidence_coverage is not None
        else "unavailable evidence coverage"
    )
    parts = [f"Scored {final_score:.1f}/100 with {coverage_text}."]
    if strongest:
        parts.append(
            "Strongest contributions: "
            + _join_phrases([_format_contribution(item) for item in strongest])
            + "."
        )
    if reductions:
        parts.append(
            "Largest point losses: "
            + _join_phrases([_format_reduction(item) for item in reductions])
            + "."
        )
    if not strongest and not reductions:
        parts.append(
            "No standout positive contributions or point losses among weighted "
            "parameters."
        )
    return " ".join(parts)


def _contribution_map(
    breakdown: Sequence[ParameterBreakdownItem],
) -> Dict[str, ParameterBreakdownItem]:
    return {item.parameter_key: item for item in breakdown}


@dataclass(frozen=True)
class ContributionDiff:
    parameter_key: str
    parameter_name: str
    delta: float
    left_contribution: float
    right_contribution: float
    left_score: Optional[float]
    right_score: Optional[float]
    left_status: str
    right_status: str


# Plain-language meaning of each matching factor in ranking prose.
_PARAMETER_NARRATIVE: Dict[str, str] = {
    "location": "proximity to the job location",
    "timing": "availability within the requested time window",
    "budget": "fit with the customer's budget",
    "required_skills": "coverage of required skills",
    "preferred_skills": "coverage of preferred skills",
    "experience_preferences": "relevant experience level",
    "experience_requirement": "relevant experience level",
    "provider_reputation_preference": "overall reputation from past reviews",
    "quality_expectations": "quality signals from past reviews",
}


def _parameter_narrative(parameter_key: str) -> str:
    key = str(parameter_key or "").strip()
    return _PARAMETER_NARRATIVE.get(key, parameter_display_name(key))


def _score_phrase(score: Optional[float], status: str) -> str:
    if status == BREAKDOWN_MISSING or score is None:
        return "no usable evidence"
    if score == 0:
        return "a score of 0"
    return f"a score of {score:.0f}"


def _material_contribution_diffs(
    left: Sequence[ParameterBreakdownItem],
    right: Sequence[ParameterBreakdownItem],
) -> List[ContributionDiff]:
    """
    contribution_difference = left - right for each parameter.

    Returns material positive diffs (left ahead), sorted by magnitude.
    """
    left_map = _contribution_map(left)
    right_map = _contribution_map(right)
    diffs: List[ContributionDiff] = []
    for key in sorted(set(left_map) | set(right_map)):
        left_item = left_map.get(key)
        right_item = right_map.get(key)
        left_c = (
            float(left_item.weighted_contribution) if left_item is not None else 0.0
        )
        right_c = (
            float(right_item.weighted_contribution)
            if right_item is not None
            else 0.0
        )
        delta = left_c - right_c
        if delta <= MATERIAL_DIFF:
            continue
        diffs.append(
            ContributionDiff(
                parameter_key=key,
                parameter_name=parameter_display_name(key),
                delta=delta,
                left_contribution=left_c,
                right_contribution=right_c,
                left_score=left_item.score if left_item is not None else None,
                right_score=right_item.score if right_item is not None else None,
                left_status=(
                    left_item.scoring_status
                    if left_item is not None
                    else BREAKDOWN_MISSING
                ),
                right_status=(
                    right_item.scoring_status
                    if right_item is not None
                    else BREAKDOWN_MISSING
                ),
            )
        )
    diffs.sort(key=lambda item: (-item.delta, item.parameter_key))
    return diffs


def _describe_advantage(diff: ContributionDiff) -> str:
    """Narrative clause explaining why one provider gained points on a factor."""
    meaning = _parameter_narrative(diff.parameter_key)
    left_phrase = _score_phrase(diff.left_score, diff.left_status)
    right_phrase = _score_phrase(diff.right_score, diff.right_status)

    if (
        diff.left_status == BREAKDOWN_SCORED
        and diff.right_status == BREAKDOWN_MISSING
    ):
        return (
            f"stronger {meaning} ({left_phrase} vs missing evidence; "
            f"+{diff.delta:.1f} pts)"
        )
    if (
        diff.left_status == BREAKDOWN_MISSING
        and diff.right_status == BREAKDOWN_SCORED
    ):
        # Should be rare in "advantage" lists (left ahead), but keep honest.
        return (
            f"{meaning} still contributed more overall despite missing evidence "
            f"(+{diff.delta:.1f} pts)"
        )
    return (
        f"stronger {meaning} ({left_phrase} vs {right_phrase}; "
        f"+{diff.delta:.1f} pts)"
    )


def _describe_disadvantage(diff: ContributionDiff) -> str:
    """
    Narrative clause when the higher-ranked provider beat the current one.

    ``diff`` is computed as previous - current (previous ahead).
    """
    meaning = _parameter_narrative(diff.parameter_key)
    # left = previous (ahead), right = current (behind)
    higher_phrase = _score_phrase(diff.left_score, diff.left_status)
    lower_phrase = _score_phrase(diff.right_score, diff.right_status)

    if (
        diff.right_status == BREAKDOWN_MISSING
        and diff.left_status == BREAKDOWN_SCORED
    ):
        return (
            f"weaker {meaning} (missing evidence vs {higher_phrase}; "
            f"−{diff.delta:.1f} pts)"
        )
    if diff.right_status == BREAKDOWN_SCORED and diff.right_score == 0:
        return (
            f"weaker {meaning} ({lower_phrase} vs {higher_phrase}; "
            f"−{diff.delta:.1f} pts)"
        )
    return (
        f"weaker {meaning} ({lower_phrase} vs {higher_phrase}; "
        f"−{diff.delta:.1f} pts)"
    )


def _format_advantage_list(
    diffs: Sequence[ContributionDiff], *, limit: int
) -> str:
    return _join_phrases(
        [_describe_advantage(item) for item in diffs[:limit]]
    )


def _format_disadvantage_list(
    diffs: Sequence[ContributionDiff], *, limit: int
) -> str:
    return _join_phrases(
        [_describe_disadvantage(item) for item in diffs[:limit]]
    )


def _provider_label(candidate: Optional[Mapping[str, Any]]) -> str:
    if not isinstance(candidate, Mapping):
        return "the next provider"
    name = str(candidate.get("full_name") or "").strip()
    if name:
        return name
    pid = str(candidate.get("provider_id") or "").strip()
    return pid or "the next provider"


def _rank_one_reason(
    *,
    score: float,
    coverage: Optional[float],
    breakdown: Sequence[ParameterBreakdownItem],
    second: Optional[Mapping[str, Any]],
    second_breakdown: Optional[Sequence[ParameterBreakdownItem]],
    total_providers: int,
) -> str:
    coverage_bit = (
        f" and {coverage:.0f}% of the applicable weight supported by valid "
        "evidence"
        if coverage is not None
        else ""
    )
    if second is None or second_breakdown is None:
        return (
            f"Ranked #1 of {total_providers} eligible providers with the best "
            f"overall match for this job ({score:.1f}/100{coverage_bit})."
        )

    second_score = _as_optional_float(second.get("final_score"))
    second_name = _provider_label(second)
    advantages = _material_contribution_diffs(breakdown, second_breakdown)
    second_score_text = (
        f"{second_score:.1f}/100" if second_score is not None else "a lower score"
    )

    if advantages:
        return (
            f"Ranked #1 of {total_providers} eligible providers with a final "
            f"matching score of {score:.1f}/100{coverage_bit}. "
            f"This provider finished ahead of {second_name} "
            f"({second_score_text}) mainly because of "
            f"{_format_advantage_list(advantages, limit=MAX_COMPARE_FACTORS)}."
        )
    return (
        f"Ranked #1 of {total_providers} eligible providers with the highest "
        f"matching score ({score:.1f}/100{coverage_bit}), edging out "
        f"{second_name} on the overall weighted total."
    )


def build_ranking_reason(
    *,
    rank: int,
    provider: Mapping[str, Any],
    breakdown: Sequence[ParameterBreakdownItem],
    previous: Optional[Mapping[str, Any]] = None,
    previous_breakdown: Optional[Sequence[ParameterBreakdownItem]] = None,
    second: Optional[Mapping[str, Any]] = None,
    second_breakdown: Optional[Sequence[ParameterBreakdownItem]] = None,
    total_providers: int,
) -> str:
    """Comparative ranking explanation from actual contribution differences."""
    score = _as_optional_float(provider.get("final_score"))
    coverage = _as_optional_float(
        provider.get("evidence_coverage", provider.get("matching_confidence"))
    )

    if score is None:
        if rank == 1 and total_providers == 1:
            return (
                "Only eligible provider in the shortlist; no final matching "
                "score was available for ordering."
            )
        return (
            f"Ranked #{rank} of {total_providers} because no final matching "
            "score was available, so providers with valid scores appear first."
        )

    if rank == 1:
        return _rank_one_reason(
            score=score,
            coverage=coverage,
            breakdown=breakdown,
            second=second,
            second_breakdown=second_breakdown,
            total_providers=total_providers,
        )

    if previous is None or previous_breakdown is None:
        return (
            f"Ranked #{rank} of {total_providers} eligible providers with an "
            f"overall matching score of {score:.1f}/100."
        )

    prev_score = _as_optional_float(previous.get("final_score"))
    prev_coverage = _as_optional_float(
        previous.get("evidence_coverage", previous.get("matching_confidence"))
    )
    prev_name = _provider_label(previous)
    behind = _material_contribution_diffs(previous_breakdown, breakdown)
    ahead = _material_contribution_diffs(breakdown, previous_breakdown)

    sentences: List[str] = []
    if prev_score is not None:
        sentences.append(
            f"Ranked #{rank} of {total_providers} eligible providers with "
            f"{score:.1f}/100, behind {prev_name} at {prev_score:.1f}/100."
        )
    else:
        sentences.append(
            f"Ranked #{rank} of {total_providers} eligible providers with "
            f"{score:.1f}/100."
        )

    if behind:
        sentences.append(
            "The gap came mainly from "
            + _format_disadvantage_list(behind, limit=MAX_COMPARE_FACTORS)
            + "."
        )
    if ahead:
        sentences.append(
            "This provider still did better on "
            + _format_advantage_list(ahead, limit=MAX_COMPARE_FACTORS)
            + "."
        )
    if not behind and not ahead:
        if (
            prev_score is not None
            and abs(prev_score - score) < 1e-9
            and prev_coverage is not None
            and coverage is not None
            and prev_coverage > coverage
        ):
            sentences.append(
                "The final scores were tied, so ranking used evidence coverage "
                f"({coverage:.0f}% vs {prev_coverage:.0f}% for {prev_name})."
            )
        else:
            sentences.append(
                f"No single parameter gap stood out; the overall weighted total "
                f"was simply lower than {prev_name}."
            )

    return " ".join(sentences)


def _ranking_sort_key(candidate: Mapping[str, Any]) -> Tuple[int, float, float, str]:
    pid = str(candidate.get("provider_id") or "")
    score = _as_optional_float(candidate.get("final_score"))
    coverage = _as_optional_float(
        candidate.get("evidence_coverage", candidate.get("matching_confidence"))
    )
    if score is None:
        return (1, 0.0, 0.0, pid)
    return (0, -float(score), -float(coverage or 0.0), pid)


def rank_and_explain_providers(
    candidates: Sequence[Mapping[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Rank eligible scored providers and attach compact explanation fields.

    Reuses existing final_score / evidence-coverage / contribution data.
    """
    ordered = sorted(
        [dict(candidate) for candidate in candidates if isinstance(candidate, Mapping)],
        key=_ranking_sort_key,
    )
    total = len(ordered)

    prepared: List[Tuple[Dict[str, Any], List[ParameterBreakdownItem]]] = []
    for candidate in ordered:
        # Normalize alias before explanations.
        coverage = _as_optional_float(
            candidate.get("evidence_coverage", candidate.get("matching_confidence"))
        )
        if coverage is not None:
            candidate["evidence_coverage"] = coverage
            candidate["matching_confidence"] = coverage
        prepared.append((candidate, build_parameter_breakdown(candidate)))

    second = prepared[1][0] if len(prepared) > 1 else None
    second_breakdown = prepared[1][1] if len(prepared) > 1 else None

    explained: List[Dict[str, Any]] = []
    previous: Optional[Dict[str, Any]] = None
    previous_breakdown: Optional[List[ParameterBreakdownItem]] = None

    for index, (candidate, breakdown) in enumerate(prepared, start=1):
        strongest, reductions = identify_score_impacts(breakdown)
        final_score = _as_optional_float(candidate.get("final_score"))
        coverage = _as_optional_float(candidate.get("evidence_coverage"))
        summary = build_matching_summary(
            final_score=final_score,
            evidence_coverage=coverage,
            strongest=strongest,
            reductions=reductions,
        )
        ranking_reason = build_ranking_reason(
            rank=index,
            provider=candidate,
            breakdown=breakdown,
            previous=previous,
            previous_breakdown=previous_breakdown,
            second=second if index == 1 else None,
            second_breakdown=second_breakdown if index == 1 else None,
            total_providers=total,
        )

        explanation = ProviderRankingExplanation(
            provider_id=str(candidate.get("provider_id") or ""),
            final_score=final_score,
            evidence_coverage=coverage,
            rank=index,
            parameter_breakdown=breakdown,
            strongest_contributions=strongest,
            largest_reductions=reductions,
            summary=summary,
            ranking_reason=ranking_reason,
        )
        payload = dict(candidate)
        explanation_dict = explanation.to_dict()
        payload["rank"] = explanation.rank
        payload["evidence_coverage"] = explanation.evidence_coverage
        payload["matching_confidence"] = explanation.evidence_coverage
        payload["parameter_breakdown"] = explanation_dict["parameter_breakdown"]
        payload["strongest_contributions"] = explanation_dict[
            "strongest_contributions"
        ]
        payload["largest_reductions"] = explanation_dict["largest_reductions"]
        payload["key_strengths"] = explanation_dict["key_strengths"]
        payload["key_weaknesses"] = explanation_dict["key_weaknesses"]
        payload["missing_evidence"] = explanation_dict["missing_evidence"]
        payload["matching_summary"] = explanation.summary
        payload["ranking_reason"] = explanation.ranking_reason
        payload["ranking_explanation"] = explanation_dict
        explained.append(payload)

        previous = payload
        previous_breakdown = breakdown

    return explained

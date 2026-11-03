"""
Step 3: suitability evaluation for eligible providers.

Applies factor-level scorers from Algorithm.matching_scores. Currently
implements required/preferred skill suitability, experience suitability,
job-aware reputation suitability, budget suitability (value-for-money from
reviews; price compatibility from preferred budget levels), relative
location suitability, availability suitability, and the common review-based
parameter scorer for remaining weighted parameters; additional factors will
be chained here without changing the public entry point.
"""

from __future__ import annotations

import logging
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence

from Algorithm.matching_scores.availability_score import (
    AvailabilityScoreResult,
    load_availability_inputs,
    score_provider_availability,
)
from Algorithm.matching_scores.budget_score import score_provider_budget
from Algorithm.matching_scores.common_parameter_score import (
    resolve_common_scorer_parameter_keys,
    score_provider_common_parameters,
)
from Algorithm.matching_scores.experience_score import score_provider_experience
from Algorithm.matching_scores.location_score import (
    LocationScoreResult,
    score_eligible_provider_locations,
)
from Algorithm.matching_scores.reputation_score import (
    DEFAULT_BAYESIAN_K,
    DIRECTION_SOURCE_PARAMETER_KEY,
    filter_mappings_for_service,
    load_active_parameter_aspect_mappings,
    load_provider_review_aspects,
    load_service_applicable_aspect_keys,
    resolve_reputation_parameter_keys,
    score_provider_reputation,
)
from Algorithm.matching_scores.skill_score import score_provider_skills
from Algorithm.step1_candidate_retrieval import RequestMatchingContext
from Algorithm.step2_eligibility import EligibilityResult

logger = logging.getLogger(__name__)


@dataclass
class SuitabilityResult:
    service_request_id: str
    service_type: str
    candidates: List[Dict[str, Any]]
    factors_evaluated: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "service_request_id": self.service_request_id,
            "service_type": self.service_type,
            "factors_evaluated": self.factors_evaluated,
            "candidate_count": len(self.candidates),
            "candidates": self.candidates,
        }


def _parameter_value(parameters: Dict[str, Any], key: str) -> Any:
    entry = parameters.get(key)
    if isinstance(entry, dict) and "value" in entry:
        return entry.get("value")
    return entry


def _score_candidate(
    candidate: Dict[str, Any],
    context: RequestMatchingContext,
    *,
    experience_benchmarks: Optional[Dict[str, Any]] = None,
    experience_preferences: Any = None,
    experience_requirement: Any = None,
    reputation_parameter_map: Optional[Mapping[str, Sequence[str]]] = None,
    reputation_preferences: Any = None,
    parameter_weights: Optional[Sequence[Mapping[str, Any]]] = None,
    provider_review_aspects: Optional[Sequence[Mapping[str, Any]]] = None,
    location_result: Optional[LocationScoreResult] = None,
    availability_result: Optional[AvailabilityScoreResult] = None,
    common_parameter_map: Optional[Mapping[str, Sequence[str]]] = None,
    customer_budget_level: Any = None,
    bayesian_k: float = DEFAULT_BAYESIAN_K,
) -> Dict[str, Any]:
    """
    Attach skill, experience, reputation, budget, location, availability, and
    common review-based parameter suitability scores to a shallow candidate copy.

    Original request fields and provider capability/review rows are not mutated.
    """
    capabilities = candidate.get("capabilities") or []
    if not isinstance(capabilities, list):
        capabilities = []

    skill_scores = score_provider_skills(
        required_skills=context.required_skills,
        preferred_skills=context.preferred_skills,
        provider_capabilities=capabilities,
        service_type_id=context.service_type_id,
    )
    skill_payload = skill_scores.to_dict()

    experience = score_provider_experience(
        required_skills=context.required_skills,
        preferred_skills=context.preferred_skills,
        provider_capabilities=capabilities,
        service_type_id=context.service_type_id,
        service_type=context.service_type,
        experience_preferences=experience_preferences,
        experience_requirement=experience_requirement,
        benchmarks=experience_benchmarks,
    )
    experience_payload = experience.to_dict()

    enriched = dict(candidate)
    enriched["required_skills_score"] = skill_payload["required_skills_score"]
    enriched["preferred_skills_score"] = skill_payload["preferred_skills_score"]
    enriched["skill_score_breakdown"] = {
        "required_skills": deepcopy(skill_payload["required_skills"]),
        "preferred_skills": deepcopy(skill_payload["preferred_skills"]),
    }
    enriched["experience_score"] = experience_payload["experience_score"]
    enriched["experience_coverage"] = experience_payload["experience_coverage"]
    enriched["experience_score_breakdown"] = deepcopy(experience_payload)

    if reputation_parameter_map:
        reputation = score_provider_reputation(
            provider_id=str(candidate.get("provider_id") or ""),
            parameter_aspect_map=reputation_parameter_map,
            review_aspects=provider_review_aspects or [],
            reputation_preferences=reputation_preferences,
            parameter_weights=parameter_weights,
            bayesian_k=bayesian_k,
        )
        reputation_payload = reputation.to_dict()
        enriched["reputation_score_breakdown"] = deepcopy(reputation_payload)
        enriched["reputation_parameter_scores"] = deepcopy(
            reputation_payload.get("parameter_scores") or {}
        )
        enriched["reputation_score"] = reputation_payload.get("score")
        enriched["provider_reputation_score"] = reputation_payload.get("score")
        enriched["reputation_raw_score"] = reputation_payload.get(
            "reputation_score"
        )
        enriched["reputation_coverage"] = reputation_payload.get("coverage")
        enriched["provider_reputation_coverage"] = reputation_payload.get(
            "coverage"
        )
        enriched["reputation_direction"] = reputation_payload.get("direction")
        enriched["reputation_distinct_review_count"] = reputation_payload.get(
            "distinct_review_count"
        )

    budget = score_provider_budget(
        provider_id=str(candidate.get("provider_id") or ""),
        review_aspects=provider_review_aspects or [],
        customer_budget_level=customer_budget_level,
        preferred_budget_levels=candidate.get("preferred_budget_levels"),
    )
    budget_payload = budget.to_dict()
    enriched["budget_score_breakdown"] = deepcopy(budget_payload)
    enriched["value_for_money_score"] = budget_payload.get(
        "value_for_money_score"
    )
    enriched["value_for_money_status"] = budget_payload.get(
        "value_for_money_status"
    )
    enriched["price_compatibility_score"] = budget_payload.get(
        "price_compatibility_score"
    )
    enriched["price_compatibility_status"] = budget_payload.get(
        "price_compatibility_status"
    )

    if location_result is not None:
        location_payload = location_result.to_dict()
        enriched["location_score"] = location_payload.get("location_score")
        enriched["location_scoring_status"] = location_payload.get(
            "scoring_status"
        )
        # Prefer scorer distance when calculated; keep prior Step 2 distance otherwise.
        if location_payload.get("distance_km") is not None:
            enriched["distance_km"] = location_payload.get("distance_km")
        elif "distance_km" not in enriched:
            enriched["distance_km"] = None

    if availability_result is not None:
        availability_payload = availability_result.to_dict()
        enriched["availability_score_breakdown"] = deepcopy(availability_payload)
        enriched["availability_score"] = availability_payload.get(
            "availability_score"
        )
        enriched["availability_scoring_status"] = availability_payload.get(
            "scoring_status"
        )

    if common_parameter_map:
        common_scores = score_provider_common_parameters(
            provider_id=str(candidate.get("provider_id") or ""),
            parameter_keys=list(common_parameter_map.keys()),
            parameter_aspect_map=common_parameter_map,
            review_aspects=provider_review_aspects or [],
            request_parameters=context.parameters,
            parameter_weights=parameter_weights,
            service_type_id=context.service_type_id,
            bayesian_k=bayesian_k,
        )
        common_payload = {
            key: result.to_dict() for key, result in common_scores.items()
        }
        enriched["common_parameter_scores"] = deepcopy(common_payload)
        enriched["common_parameter_score_breakdown"] = deepcopy(common_payload)

    return enriched


def evaluate_provider_suitability(
    context: RequestMatchingContext,
    eligibility: EligibilityResult,
    *,
    experience_benchmarks: Optional[Dict[str, Any]] = None,
    client: Any = None,
    reputation_mappings: Optional[Mapping[str, Sequence[str]]] = None,
    provider_review_aspects_by_id: Optional[
        Mapping[str, Sequence[Mapping[str, Any]]]
    ] = None,
    parameter_weights: Optional[Sequence[Mapping[str, Any]]] = None,
    service_applicable_aspect_keys: Optional[Sequence[str]] = None,
    availability_weekly_by_provider: Optional[
        Mapping[str, Sequence[Mapping[str, Any]]]
    ] = None,
    availability_unavailability_by_provider: Optional[
        Mapping[str, Sequence[Mapping[str, Any]]]
    ] = None,
    availability_bookings_by_provider: Optional[
        Mapping[str, Sequence[Mapping[str, Any]]]
    ] = None,
    bayesian_k: float = DEFAULT_BAYESIAN_K,
) -> SuitabilityResult:
    """
    Score each eligible provider on currently implemented suitability factors.
    """
    raw_prefs_entry = context.parameters.get("experience_preferences")
    raw_requirement_entry = context.parameters.get("experience_requirement")
    experience_preferences = _parameter_value(
        context.parameters, "experience_preferences"
    )
    experience_requirement = _parameter_value(
        context.parameters, "experience_requirement"
    )

    logger.warning(
        "[experience_scorer] request_id=%s service_type=%s "
        "raw_parameter_entry=%r unwrapped_preferences=%r "
        "raw_requirement_entry=%r unwrapped_requirement=%r "
        "parameter_keys=%s",
        context.service_request_id,
        context.service_type,
        raw_prefs_entry,
        experience_preferences,
        raw_requirement_entry,
        experience_requirement,
        sorted(str(key) for key in (context.parameters or {}).keys()),
    )
    print(
        "[experience_scorer] INPUT",
        {
            "request_id": context.service_request_id,
            "service_type": context.service_type,
            "raw_parameter_entry": raw_prefs_entry,
            "unwrapped_preferences": experience_preferences,
            "raw_requirement_entry": raw_requirement_entry,
            "unwrapped_requirement": experience_requirement,
        },
        flush=True,
    )

    applicable_aspects: Optional[Sequence[str]] = service_applicable_aspect_keys
    if applicable_aspects is None and client is not None:
        loaded_applicable = load_service_applicable_aspect_keys(
            client, context.service_type_id
        )
        if loaded_applicable is not None:
            applicable_aspects = sorted(loaded_applicable)

    full_mappings: Dict[str, List[str]] = (
        {str(k): list(v) for k, v in reputation_mappings.items()}
        if isinstance(reputation_mappings, Mapping)
        else {}
    )
    if not full_mappings and client is not None:
        full_mappings = load_active_parameter_aspect_mappings(
            client,
            service_taxonomy_id=context.service_type_id,
            applicable_aspect_keys=applicable_aspects,
        )
    elif applicable_aspects is not None:
        full_mappings = filter_mappings_for_service(
            full_mappings, applicable_aspect_keys=applicable_aspects
        )

    eligible_reputation_keys = resolve_reputation_parameter_keys(
        context.parameters, full_mappings
    )
    reputation_parameter_map = {
        key: list(full_mappings.get(key) or [])
        for key in eligible_reputation_keys
        if full_mappings.get(key)
    }

    provider_ids = [
        str(c.get("provider_id") or "")
        for c in eligibility.eligible_candidates
        if isinstance(c, dict) and c.get("provider_id")
    ]

    aspects_by_provider: Dict[str, List[Dict[str, Any]]] = {
        pid: [] for pid in provider_ids
    }
    # Review aspects feed both reputation and budget (value_for_money).
    if isinstance(provider_review_aspects_by_id, Mapping):
        for pid, rows in provider_review_aspects_by_id.items():
            aspects_by_provider[str(pid)] = [dict(row) for row in (rows or [])]
    elif client is not None and provider_ids:
        loaded = load_provider_review_aspects(client, provider_ids)
        for pid, rows in loaded.items():
            aspects_by_provider[str(pid)] = list(rows or [])

    if reputation_parameter_map:
        logger.info(
            "[reputation_scorer] request_id=%s service_type=%s "
            "service_type_id=%s providers=%d evidence_parameters=%s "
            "aspect_map=%s",
            context.service_request_id,
            context.service_type,
            context.service_type_id,
            len(provider_ids),
            sorted(reputation_parameter_map.keys()),
            {
                key: list(aspects)
                for key, aspects in sorted(reputation_parameter_map.items())
            },
        )

    reputation_preferences = _parameter_value(
        context.parameters, DIRECTION_SOURCE_PARAMETER_KEY
    )
    if reputation_preferences is None:
        reputation_preferences = {
            "direction": "maximize",
            "importance": "medium",
        }

    customer_budget_level = _parameter_value(context.parameters, "budget")
    logger.info(
        "[budget_scorer] request_id=%s providers=%d customer_budget=%r",
        context.service_request_id,
        len(provider_ids),
        customer_budget_level,
    )

    # Relative location scores need the full eligible pool for d_max.
    location_by_provider = score_eligible_provider_locations(
        candidates=eligibility.eligible_candidates,
        customer_latitude=context.latitude,
        customer_longitude=context.longitude,
        delivery_type=context.delivery_type,
    )

    timing_value = _parameter_value(context.parameters, "timing")
    weekly_by_provider: Dict[str, List[Dict[str, Any]]] = {
        pid: [] for pid in provider_ids
    }
    unavailability_by_provider: Dict[str, List[Dict[str, Any]]] = {
        pid: [] for pid in provider_ids
    }
    bookings_by_provider: Dict[str, List[Dict[str, Any]]] = {
        pid: [] for pid in provider_ids
    }
    if isinstance(availability_weekly_by_provider, Mapping):
        for pid, rows in availability_weekly_by_provider.items():
            weekly_by_provider[str(pid)] = [dict(row) for row in (rows or [])]
    if isinstance(availability_unavailability_by_provider, Mapping):
        for pid, rows in availability_unavailability_by_provider.items():
            unavailability_by_provider[str(pid)] = [
                dict(row) for row in (rows or [])
            ]
    if isinstance(availability_bookings_by_provider, Mapping):
        for pid, rows in availability_bookings_by_provider.items():
            bookings_by_provider[str(pid)] = [dict(row) for row in (rows or [])]

    injected_availability = any(
        isinstance(payload, Mapping)
        for payload in (
            availability_weekly_by_provider,
            availability_unavailability_by_provider,
            availability_bookings_by_provider,
        )
    )
    if not injected_availability and client is not None and provider_ids:
        loaded = load_availability_inputs(client, provider_ids)
        weekly_by_provider = {
            pid: list(rows or [])
            for pid, rows in (loaded.get("weekly_by_provider") or {}).items()
        }
        unavailability_by_provider = {
            pid: list(rows or [])
            for pid, rows in (
                loaded.get("unavailability_by_provider") or {}
            ).items()
        }
        bookings_by_provider = {
            pid: list(rows or [])
            for pid, rows in (loaded.get("bookings_by_provider") or {}).items()
        }

    logger.info(
        "[availability_scorer] request_id=%s providers=%d timing=%r",
        context.service_request_id,
        len(provider_ids),
        timing_value,
    )

    availability_by_provider: Dict[str, AvailabilityScoreResult] = {
        pid: score_provider_availability(
            provider_id=pid,
            timing=timing_value,
            weekly_slots=weekly_by_provider.get(pid) or [],
            unavailability=unavailability_by_provider.get(pid) or [],
            bookings=bookings_by_provider.get(pid) or [],
        )
        for pid in provider_ids
    }

    # Weighted parameters without a dedicated scorer, when review mappings exist.
    common_parameter_keys = resolve_common_scorer_parameter_keys(
        parameter_weights, full_mappings
    )
    common_parameter_map = {
        key: list(full_mappings.get(key) or [])
        for key in common_parameter_keys
        if full_mappings.get(key)
    }
    if common_parameter_map:
        logger.info(
            "[common_parameter_scorer] request_id=%s providers=%d "
            "parameters=%s aspect_map=%s",
            context.service_request_id,
            len(provider_ids),
            sorted(common_parameter_map.keys()),
            {
                key: list(aspects)
                for key, aspects in sorted(common_parameter_map.items())
            },
        )

    scored_candidates = [
        _score_candidate(
            candidate,
            context,
            experience_benchmarks=experience_benchmarks,
            experience_preferences=experience_preferences,
            experience_requirement=experience_requirement,
            reputation_parameter_map=reputation_parameter_map or None,
            reputation_preferences=reputation_preferences,
            parameter_weights=parameter_weights,
            provider_review_aspects=aspects_by_provider.get(
                str(candidate.get("provider_id") or ""), []
            ),
            location_result=location_by_provider.get(
                str(candidate.get("provider_id") or "")
            ),
            availability_result=availability_by_provider.get(
                str(candidate.get("provider_id") or "")
            ),
            common_parameter_map=common_parameter_map or None,
            customer_budget_level=customer_budget_level,
            bayesian_k=bayesian_k,
        )
        for candidate in eligibility.eligible_candidates
    ]

    factors = [
        "required_skills",
        "preferred_skills",
        "experience",
        "location",
        "budget",
        "availability",
    ]
    if reputation_parameter_map:
        factors.append("reputation")
    if common_parameter_map:
        factors.append("common_review_parameters")

    return SuitabilityResult(
        service_request_id=eligibility.service_request_id,
        service_type=eligibility.service_type,
        candidates=scored_candidates,
        factors_evaluated=factors,
    )

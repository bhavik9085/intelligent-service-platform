"""
Matching pipeline orchestrator.

Runs candidate retrieval, eligibility filtering, cached/generated context-aware
weights, suitability scoring, final matching score aggregation, then
deterministic provider ranking and matching explanations for every eligible
provider. Later stages can still be chained here without changing the public
API surface.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from Algorithm.matching_scores.final_matching_score import (
    attach_final_matching_scores,
)
from Algorithm.matching_scores.ranking_explanation import (
    build_job_matching_priorities,
    rank_and_explain_providers,
)
from Algorithm.step1_candidate_retrieval import (
    build_request_context,
    retrieve_provider_candidates,
)
from Algorithm.step2_eligibility import filter_provider_candidates
from Algorithm.step3_suitability import evaluate_provider_suitability
from Algorithm.step4_context_aware_weights import run_context_aware_weight_generation


def run_matching_pipeline(
    client: Any,
    service_request_id: str,
    *,
    chat_history: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    """
    Execute the matching pipeline for a confirmed service request.

    Stage progress so far:
      1. Candidate retrieval  ← implemented
      2. Eligibility          ← implemented
      3. Context-aware weights← cached in DB or generated once
      4. Suitability          ← skill / experience / reputation / budget /
                                location / availability / common review params
      5. Score aggregation    ← final matching score + confidence
      6. Final ranking        ← rank by score/confidence + explanations
      7. Explanation          ← folded into ranking (template-based)
    """
    context = build_request_context(client, service_request_id)
    step1 = retrieve_provider_candidates(client, service_request_id, context=context)
    payload = step1.to_dict()
    step2 = filter_provider_candidates(client, step1, context)
    eligibility_payload = step2.to_dict()

    payload["stage"] = "eligibility_evaluation"
    payload["completed_stages"] = ["candidate_retrieval", "eligibility_evaluation"]
    payload["pending_stages"] = [
        "context_aware_weight_application",
        "suitability_evaluation",
        "score_aggregation",
        "final_ranking",
        "recommendation_explanation",
    ]
    payload["candidate_count"] = eligibility_payload["eligible_count"]
    payload["candidates"] = eligibility_payload["eligible_candidates"]
    payload.update(
        {
            "applied_constraints": eligibility_payload.get("applied_constraints", []),
            "soft_steps_applied": eligibility_payload.get("soft_steps_applied", []),
            "skills_considered": eligibility_payload.get("skills_considered", []),
            "hard_excluded_count": eligibility_payload.get("hard_excluded_count", 0),
            "excluded_count": eligibility_payload["excluded_count"],
            "excluded_candidates": eligibility_payload["excluded_candidates"],
            "unknown_count": eligibility_payload.get("unknown_count", 0),
            "unknown_candidates": eligibility_payload.get("unknown_candidates", []),
        }
    )

    # Weights: reuse DB row when present; otherwise call agent once and persist.
    weight_result = run_context_aware_weight_generation(
        client,
        service_request_id=service_request_id,
        matching_roles=context.matching_roles,
        chat_history=chat_history,
    )
    weight_source = str(weight_result.get("source") or "generated")
    payload["weight_generation_status"] = str(weight_result.get("status") or "error")
    payload["weight_source"] = weight_source
    if weight_result.get("status") == "success":
        payload["parameter_weights"] = weight_result.get("parameter_weights") or []
        payload["weight_generation_error"] = None
        if "context_aware_weight_generation" not in payload["completed_stages"]:
            payload["completed_stages"] = [
                *payload["completed_stages"],
                "context_aware_weight_generation",
            ]
        payload["pending_stages"] = [
            stage
            for stage in payload["pending_stages"]
            if stage != "context_aware_weight_application"
        ]
    else:
        payload["parameter_weights"] = []
        payload["weight_generation_error"] = str(
            weight_result.get("message") or "Weight generation failed."
        )

    # Suitability: score remaining (eligible) providers after weights resolve.
    # Reputation uses job-parameter review evidence weighted by parameter_weights.
    step3 = evaluate_provider_suitability(
        context,
        step2,
        client=client,
        parameter_weights=payload.get("parameter_weights") or [],
    )
    suitability_payload = step3.to_dict()
    payload["stage"] = "suitability_evaluation"
    payload["candidates"] = suitability_payload["candidates"]
    payload["candidate_count"] = suitability_payload["candidate_count"]
    payload["suitability_factors_evaluated"] = suitability_payload[
        "factors_evaluated"
    ]
    if "suitability_evaluation" not in payload["completed_stages"]:
        payload["completed_stages"] = [
            *payload["completed_stages"],
            "suitability_evaluation",
        ]
    payload["pending_stages"] = [
        stage
        for stage in payload["pending_stages"]
        if stage != "suitability_evaluation"
    ]

    # Final score: weighted sum of scorer outputs using generated weights only.
    scored_candidates = attach_final_matching_scores(
        payload.get("candidates") or [],
        payload.get("parameter_weights") or [],
    )
    payload["stage"] = "score_aggregation"
    payload["candidates"] = scored_candidates
    payload["candidate_count"] = len(scored_candidates)
    if "score_aggregation" not in payload["completed_stages"]:
        payload["completed_stages"] = [
            *payload["completed_stages"],
            "score_aggregation",
        ]
    payload["pending_stages"] = [
        stage
        for stage in payload["pending_stages"]
        if stage != "score_aggregation"
    ]

    # Ranking + deterministic explanations (no LLM, no persistence).
    ranked_candidates = rank_and_explain_providers(payload.get("candidates") or [])
    payload["stage"] = "final_ranking"
    payload["candidates"] = ranked_candidates
    payload["candidate_count"] = len(ranked_candidates)
    payload["job_matching_priorities"] = build_job_matching_priorities(
        payload.get("parameter_weights") or []
    )
    if "final_ranking" not in payload["completed_stages"]:
        payload["completed_stages"] = [
            *payload["completed_stages"],
            "final_ranking",
            "recommendation_explanation",
        ]
    payload["pending_stages"] = [
        stage
        for stage in payload["pending_stages"]
        if stage not in {"final_ranking", "recommendation_explanation"}
    ]

    return payload

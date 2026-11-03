"""
Provider capabilities workflow orchestrator.

Runs the Provider Capabilities Extraction Agent with taxonomy / skill
approval loops, then returns a validated collecting or ready_for_review
response for the frontend. Database writes of confirmed experience happen
in the backend after the provider reviews the result.
"""

from __future__ import annotations

import logging
from typing import Any, Callable

from supabase import Client

from agents.provider_capabilities_agent import (
    ProviderCapabilitiesAgentError,
    run_provider_capabilities_agent,
)
from agents.schema_review_agent import SchemaReviewAgentError, run_schema_review_agent
from agents.skill_approval_agent import (
    SkillApprovalAgentError,
    run_skill_approval_agent,
)
from context.manager import get_context, refresh_context, refresh_skills_context
from workflow.capabilities_validator import (
    CapabilitiesValidationError,
    apply_skill_decisions_to_experience,
    capabilities_proposal_fingerprint,
    format_capabilities_feedback,
    normalize_proposed_skills_for_approval,
    validate_capabilities_structure,
    validate_experience_against_taxonomy,
)
from workflow.errors import (
    ApprovalCycleExhausted,
    ClientStateError,
    SchemaRegistrationError,
    ValidationRetryExhausted,
    WorkflowError,
)
from workflow.limits import MAX_APPROVAL_CYCLES, MAX_CONTENT_ATTEMPTS, MAX_JSON_ATTEMPTS
from workflow.schema_approval import process_approval_required
from workflow.skill_approval import process_proposed_skills
from workflow.snapshot import load_snapshot

logger = logging.getLogger(__name__)

CapabilitiesFn = Callable[[dict[str, Any]], dict[str, Any]]
ReviewFn = Callable[[dict[str, Any]], dict[str, Any]]
SkillApproveFn = Callable[[dict[str, Any]], dict[str, Any]]


async def handle_provider_capabilities_request(
    client: Client,
    *,
    provider_message: str,
    previous_response: dict[str, Any] | None = None,
    capabilities_fn: CapabilitiesFn | None = None,
    review_fn: ReviewFn | None = None,
    skill_approve_fn: SkillApproveFn | None = None,
) -> dict[str, Any]:
    if not provider_message or not str(provider_message).strip():
        raise ClientStateError("provider_message is required.")

    previous = _validate_previous(previous_response)
    current_experience = _experience_from_previous(previous)
    workflow_stage = _workflow_stage_from_previous(previous)

    try:
        ctx = await get_context(client)
    except RuntimeError as exc:
        raise WorkflowError(str(exc), status_code=503) from exc

    snapshot = load_snapshot(client)
    run_caps = capabilities_fn or run_provider_capabilities_agent
    run_review = review_fn or run_schema_review_agent
    run_skill_approve = skill_approve_fn or run_skill_approval_agent

    approval_mappings: list[dict[str, Any]] = []
    seen_proposals: set[tuple] = set()

    for cycle in range(1, MAX_APPROVAL_CYCLES + 1):
        response = _run_capabilities_until_valid(
            run_caps=run_caps,
            workflow_stage=workflow_stage,
            provider_message=provider_message,
            current_experience=current_experience,
            service_taxonomy=ctx.provider_capabilities_taxonomy,
            approval_mappings=approval_mappings,
        )

        status = response.get("status")

        if status == "approval_required":
            fingerprint = capabilities_proposal_fingerprint(response)
            if fingerprint in seen_proposals:
                raise ApprovalCycleExhausted(
                    "Repeated unresolved approval proposals were detected."
                )
            seen_proposals.add(fingerprint)

            proposed_skills = response.get("proposed_skills") or []
            proposed_taxonomy = response.get("proposed_taxonomy_entries") or []

            if proposed_skills:
                try:
                    _current, skills_changed, skill_mappings = (
                        await _resolve_proposed_skills(
                            client=client,
                            snapshot=snapshot,
                            response=response,
                            service_taxonomy_with_skills=(
                                ctx.service_taxonomy_with_skills
                            ),
                            run_skill_approve=run_skill_approve,
                        )
                    )
                except (SkillApprovalAgentError, SchemaRegistrationError) as exc:
                    raise WorkflowError(str(exc), status_code=502) from exc

                approval_mappings = _merge_mappings(
                    approval_mappings, skill_mappings
                )
                if skills_changed:
                    await refresh_skills_context(client)
                    ctx = await get_context(client)
                    snapshot = load_snapshot(client)
                workflow_stage = "experience_collection_in_progress"
                continue

            if proposed_taxonomy:
                try:
                    new_mappings, schema_changed = process_approval_required(
                        client=client,
                        snapshot=snapshot,
                        approval_response={
                            "proposed_keys": [],
                            "proposed_taxonomy_entries": proposed_taxonomy,
                        },
                        parameter_registry=ctx.parameter_registry,
                        service_taxonomy=ctx.service_taxonomy,
                        run_review=run_review,
                    )
                except (SchemaReviewAgentError, SchemaRegistrationError) as exc:
                    raise WorkflowError(str(exc), status_code=502) from exc

                approval_mappings = _merge_mappings(
                    approval_mappings, new_mappings
                )
                if schema_changed:
                    await refresh_context(client)
                    ctx = await get_context(client)
                    snapshot = load_snapshot(client)
                workflow_stage = "experience_collection_in_progress"
                continue

            raise WorkflowError(
                "approval_required response contained no actionable proposals.",
                status_code=502,
            )

        # Normal collecting / ready_for_review — taxonomy-validate experience.
        try:
            cleaned = validate_experience_against_taxonomy(
                response.get("experience") or [],
                snapshot,
                require_complete=status == "ready_for_review",
            )
        except CapabilitiesValidationError as exc:
            response = _run_capabilities_until_valid(
                run_caps=run_caps,
                workflow_stage=workflow_stage,
                provider_message=provider_message,
                current_experience=current_experience,
                service_taxonomy=ctx.provider_capabilities_taxonomy,
                approval_mappings=approval_mappings,
                initial_feedback=format_capabilities_feedback(exc),
            )
            if response.get("status") == "approval_required":
                continue
            try:
                cleaned = validate_experience_against_taxonomy(
                    response.get("experience") or [],
                    snapshot,
                    require_complete=response.get("status") == "ready_for_review",
                )
            except CapabilitiesValidationError as retry_exc:
                raise WorkflowError(str(retry_exc), status_code=502) from retry_exc
            status = response.get("status")

        result = {
            "status": status,
            "experience": cleaned,
            "next_question": response.get("next_question"),
        }
        if status == "ready_for_review":
            result["next_question"] = None
            result["ready_for_provider_review"] = True
        else:
            result["ready_for_provider_review"] = False
        return result

    raise ApprovalCycleExhausted(
        f"Provider capabilities approval did not complete after "
        f"{MAX_APPROVAL_CYCLES} cycles."
    )


def validate_experience_for_save(
    client: Client, experience: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Final taxonomy gate before persisting confirmed provider experience."""
    if not isinstance(experience, list) or not experience:
        raise ClientStateError("experience must be a non-empty array.")
    snapshot = load_snapshot(client)
    return validate_experience_against_taxonomy(
        experience, snapshot, require_complete=True
    )


def _run_capabilities_until_valid(
    *,
    run_caps: CapabilitiesFn,
    workflow_stage: str,
    provider_message: str,
    current_experience: list[dict[str, Any]],
    service_taxonomy: str,
    approval_mappings: list[dict[str, Any]],
    initial_feedback: str | None = None,
) -> dict[str, Any]:
    feedback = initial_feedback
    last_error: Exception | None = None

    for attempt in range(1, max(MAX_JSON_ATTEMPTS, MAX_CONTENT_ATTEMPTS) + 1):
        payload = {
            "workflow_stage": workflow_stage,
            "provider_message": provider_message,
            "current_experience": current_experience,
            "service_taxonomy": service_taxonomy,
            "approval_mappings": approval_mappings,
        }
        if feedback:
            payload["validation_feedback"] = feedback

        try:
            response = run_caps(payload)
            validate_capabilities_structure(response)
            return response
        except ProviderCapabilitiesAgentError as exc:
            last_error = exc
            feedback = (
                "VALIDATION_FEEDBACK: Previous response was invalid JSON or "
                f"missing required keys. {exc} Return valid JSON only."
            )
            logger.warning(
                "Capabilities agent structural failure (attempt %d): %s",
                attempt,
                exc,
            )
        except CapabilitiesValidationError as exc:
            last_error = exc
            feedback = format_capabilities_feedback(exc)
            logger.warning(
                "Capabilities validation failure (attempt %d): %s",
                attempt,
                exc,
            )

    raise ValidationRetryExhausted(
        f"Provider capabilities agent did not return a valid response. "
        f"Last error: {last_error}"
    )


async def _resolve_proposed_skills(
    *,
    client: Client,
    snapshot,
    response: dict[str, Any],
    service_taxonomy_with_skills: str,
    run_skill_approve: SkillApproveFn,
) -> tuple[list[dict[str, Any]], bool, list[dict[str, Any]]]:
    """
    Resolve skill proposals from an approval_required response.

    Experience is usually empty on skill-approval turns; decisions are returned
    as APPROVAL_MAPPINGS for the next agent invocation.
    """
    grouped = normalize_proposed_skills_for_approval(
        response.get("proposed_skills") or []
    )
    experience = list(response.get("experience") or [])
    skills_changed = False
    mappings: list[dict[str, Any]] = []
    decisions_by_service: dict[str, list[dict[str, Any]]] = {}

    for service_type, proposals in grouped.items():
        decisions, changed = process_proposed_skills(
            client=client,
            snapshot=snapshot,
            service_type=service_type,
            proposed_skills=proposals,
            service_taxonomy_with_skills=service_taxonomy_with_skills,
            customer_request={"experience": experience},
            run_approval=run_skill_approve,
        )
        skills_changed = skills_changed or changed
        decisions_by_service[service_type] = decisions
        for decision in decisions:
            mappings.append(
                {
                    "proposed_skill": decision.get("proposed_skill"),
                    "action": decision.get("decision"),
                    "maps_to": decision.get("canonical_skill"),
                    "service_type": service_type,
                    "reason": decision.get("reason"),
                }
            )
        if changed:
            snapshot = load_snapshot(client)

    updated = (
        apply_skill_decisions_to_experience(experience, decisions_by_service)
        if experience
        else experience
    )
    return updated, skills_changed, mappings


def _validate_previous(
    previous_response: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if previous_response is None:
        return None
    if not isinstance(previous_response, dict):
        raise ClientStateError("previous_response must be an object.")
    status = previous_response.get("status")
    if status not in {"collecting", "ready_for_review"}:
        raise ClientStateError(
            "previous_response.status must be collecting or ready_for_review."
        )
    if not isinstance(previous_response.get("experience"), list):
        raise ClientStateError("previous_response.experience must be an array.")
    return previous_response


def _experience_from_previous(
    previous: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    if not previous:
        return []
    experience = previous.get("experience") or []
    return experience if isinstance(experience, list) else []


def _workflow_stage_from_previous(previous: dict[str, Any] | None) -> str:
    if previous is None:
        return "experience_collection_start"
    if previous.get("status") == "ready_for_review":
        return "experience_ready_for_review"
    return "experience_collection_in_progress"


def _merge_mappings(
    existing: list[dict[str, Any]], new_items: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    merged = list(existing)
    for item in new_items:
        if item not in merged:
            merged.append(item)
    return merged

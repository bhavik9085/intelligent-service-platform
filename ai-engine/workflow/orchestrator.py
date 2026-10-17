"""
Request refinement workflow orchestrator.

Loads agent context, calls the Refinement Agent, validates every response,
handles approval_required via the Schema Review Agent and Supabase writes,
runs Skill Extraction / Skill Approval when redirected, then returns only a
complete validated success response.
"""

from __future__ import annotations

import logging
from typing import Any, Callable

from supabase import Client

from agents.refinement_agent import RefinementAgentError, run_refinement_agent
from agents.schema_review_agent import SchemaReviewAgentError, run_schema_review_agent
from agents.skill_approval_agent import (
    SkillApprovalAgentError,
    run_skill_approval_agent,
)
from agents.skill_extraction_agent import (
    SkillExtractionAgentError,
    run_skill_extraction_agent,
)
from context.manager import get_context, refresh_context, refresh_skills_context
from workflow.client_state import (
    extract_current_request,
    validate_previous_response,
    workflow_stage_from_previous,
)
from workflow.errors import (
    ApprovalCycleExhausted,
    ClientStateError,
    SchemaRegistrationError,
    ValidationRetryExhausted,
    WorkflowError,
)
from workflow.limits import MAX_APPROVAL_CYCLES, MAX_CONTENT_ATTEMPTS, MAX_JSON_ATTEMPTS
from workflow.location import (
    apply_location_ui_signal,
    merge_confirmed_location,
    validate_location_payload,
)
from workflow.refinement_validator import (
    ResponseValidationError,
    format_validation_feedback,
    proposal_fingerprint,
    validate_approval_payload,
    validate_json_structure,
    validate_success_content,
)
from workflow.schema_approval import process_approval_required
from workflow.skill_approval import (
    apply_skills_to_request,
    build_final_skill_lists,
    process_proposed_skills,
)
from workflow.snapshot import SchemaSnapshot, load_snapshot
from workflow.timing import parse_runtime_context

logger = logging.getLogger(__name__)

RefineFn = Callable[[dict[str, Any]], dict[str, Any]]
ReviewFn = Callable[[dict[str, Any]], dict[str, Any]]
SkillExtractFn = Callable[[dict[str, Any]], dict[str, Any]]
SkillApproveFn = Callable[[dict[str, Any]], dict[str, Any]]


async def handle_refinement_request(
    client: Client,
    *,
    customer_message: str,
    previous_response: dict[str, Any] | None = None,
    runtime_context: dict[str, Any] | None = None,
    location: dict[str, Any] | None = None,
    refine_fn: RefineFn | None = None,
    review_fn: ReviewFn | None = None,
    skill_extract_fn: SkillExtractFn | None = None,
    skill_approve_fn: SkillApproveFn | None = None,
) -> dict[str, Any]:
    """
    Execute the full request-refinement workflow.

    Returns the complete validated Refinement Agent success response,
    with skills applied when skill extraction was triggered.
    """
    if not customer_message or not str(customer_message).strip():
        raise ClientStateError("customer_message is required.")

    current_datetime, browser_timezone = parse_runtime_context(runtime_context)

    previous: dict[str, Any] | None = None
    if previous_response is not None:
        previous = validate_previous_response(previous_response)

    confirmed_location: dict[str, Any] | None = None
    if location is not None:
        confirmed_location = validate_location_payload(location)

    try:
        ctx = await get_context(client)
    except RuntimeError as exc:
        raise WorkflowError(str(exc), status_code=503) from exc

    snapshot = load_snapshot(client)
    refine = refine_fn or run_refinement_agent
    review = review_fn or run_schema_review_agent
    extract_skills = skill_extract_fn or run_skill_extraction_agent
    approve_skills = skill_approve_fn or run_skill_approval_agent

    current_request = extract_current_request(previous)
    if confirmed_location is not None:
        current_request = merge_confirmed_location(
            current_request, confirmed_location
        )
    workflow_stage = workflow_stage_from_previous(previous)
    approval_mappings: list[dict[str, Any]] = []
    seen_proposals: set[tuple[tuple[str, ...], tuple[str, ...]]] = set()

    for cycle in range(1, MAX_APPROVAL_CYCLES + 1):
        response = _run_refinement_until_valid(
            refine_fn=refine,
            snapshot=snapshot,
            workflow_stage=workflow_stage,
            customer_message=customer_message,
            current_request=current_request,
            parameter_registry=ctx.parameter_registry,
            service_taxonomy=ctx.service_taxonomy,
            approval_mappings=approval_mappings,
            current_datetime=current_datetime,
            timezone=browser_timezone,
        )

        if response.get("status") == "success":
            response = apply_location_ui_signal(response)
            if _should_run_skill_extraction(response):
                response = await _run_skill_pipeline(
                    client=client,
                    snapshot=snapshot,
                    response=response,
                    customer_message=customer_message,
                    service_taxonomy_with_skills=ctx.service_taxonomy_with_skills,
                    extract_fn=extract_skills,
                    approve_fn=approve_skills,
                )
                # Skills context may have advanced; keep local cache coherent.
                ctx = await get_context(client)
                snapshot = load_snapshot(client)
            return response

        fingerprint = proposal_fingerprint(response)
        if fingerprint in seen_proposals:
            raise ApprovalCycleExhausted(
                "Repeated unresolved schema proposals were detected. "
                "The Refinement Agent must use existing registered entries "
                "or ask a clarification question instead of proposing the "
                "same unapproved keys again."
            )
        seen_proposals.add(fingerprint)

        logger.info(
            "approval_required received (cycle %d/%d); running schema review.",
            cycle,
            MAX_APPROVAL_CYCLES,
        )

        try:
            new_mappings, schema_changed = process_approval_required(
                client=client,
                snapshot=snapshot,
                approval_response=response,
                parameter_registry=ctx.parameter_registry,
                service_taxonomy=ctx.service_taxonomy,
                run_review=review,
            )
        except (SchemaReviewAgentError, RefinementAgentError) as exc:
            raise WorkflowError(str(exc), status_code=502) from exc

        approval_mappings = _merge_mappings(approval_mappings, new_mappings)

        if schema_changed:
            await refresh_context(client)
            ctx = await get_context(client)
            snapshot = load_snapshot(client)

        workflow_stage = workflow_stage_from_previous(previous) or "refinement_in_progress"

    raise ApprovalCycleExhausted(
        f"Schema approval did not produce a valid refined request after "
        f"{MAX_APPROVAL_CYCLES} cycles."
    )


def _should_run_skill_extraction(response: dict[str, Any]) -> bool:
    return (
        response.get("redirect_to_skill_extractor") is True
        and response.get("refinement_status") == "ready_for_review"
    )


async def _run_skill_pipeline(
    *,
    client: Client,
    snapshot: SchemaSnapshot,
    response: dict[str, Any],
    customer_message: str,
    service_taxonomy_with_skills: str,
    extract_fn: SkillExtractFn,
    approve_fn: SkillApproveFn,
) -> dict[str, Any]:
    """
    Run Skill Extraction (+ optional Skill Approval) and merge results into
    the refinement success response.
    """
    logger.info(
        "Skill extraction triggered "
        "(redirect_to_skill_extractor=true, refinement_status=ready_for_review)."
    )

    extraction = _run_skill_extraction_until_valid(
        extract_fn=extract_fn,
        snapshot=snapshot,
        customer_request=response,
        customer_message=customer_message,
        service_taxonomy_with_skills=service_taxonomy_with_skills,
    )

    if extraction.get("status") == "error":
        raise WorkflowError(
            extraction.get("message")
            or "Skill Extraction Agent returned an error.",
            status_code=502,
        )

    service_type = str(extraction.get("service_type") or "").strip()
    node = snapshot.get_taxonomy(slug=service_type, name=service_type)
    if node is None or node.entry_type != "service_type":
        raise WorkflowError(
            f"Skill Extraction returned unapproved service_type '{service_type}'.",
            status_code=502,
        )

    # Align extracted service_type with the registered slug.
    service_type = node.slug

    proposed = [
        item
        for item in (extraction.get("proposed_skills") or [])
        if isinstance(item, dict)
    ]

    decisions: list[dict[str, Any]] = []
    if proposed:
        try:
            decisions, skills_changed = process_proposed_skills(
                client=client,
                snapshot=snapshot,
                service_type=service_type,
                proposed_skills=proposed,
                service_taxonomy_with_skills=service_taxonomy_with_skills,
                customer_request=response,
                run_approval=approve_fn,
            )
        except (
            SkillApprovalAgentError,
            SchemaRegistrationError,
            ValidationRetryExhausted,
        ) as exc:
            raise WorkflowError(str(exc), status_code=502) from exc

        if skills_changed:
            await refresh_skills_context(client)
            snapshot = load_snapshot(client)

    required, preferred = build_final_skill_lists(
        extraction=extraction,
        decisions=decisions,
        snapshot=snapshot,
        service_type=service_type,
    )

    updated = apply_skills_to_request(
        response,
        required_skills=required,
        preferred_skills=preferred,
    )

    # Re-validate content after skill merge (registered keys only).
    try:
        validate_success_content(updated, snapshot)
    except ResponseValidationError as exc:
        raise WorkflowError(
            f"Skill merge failed validation: {exc}",
            status_code=502,
        ) from exc

    logger.info(
        "Skill extraction complete for '%s': %d required, %d preferred, "
        "%d approval decisions.",
        service_type,
        len(required),
        len(preferred),
        len(decisions),
    )
    return updated


def _run_skill_extraction_until_valid(
    *,
    extract_fn: SkillExtractFn,
    snapshot: SchemaSnapshot,
    customer_request: dict[str, Any],
    customer_message: str,
    service_taxonomy_with_skills: str,
) -> dict[str, Any]:
    validation_feedback: str | None = None
    last_error = "Skill Extraction Agent returned an invalid response."

    for attempt in range(1, max(MAX_JSON_ATTEMPTS, MAX_CONTENT_ATTEMPTS) + 1):
        payload: dict[str, Any] = {
            "trigger": "request_ready_for_review",
            "customer_request": customer_request,
            "customer_message": customer_message,
            "service_taxonomy": service_taxonomy_with_skills,
        }
        if validation_feedback:
            payload["validation_feedback"] = validation_feedback

        try:
            raw = extract_fn(payload)
        except SkillExtractionAgentError as exc:
            last_error = str(exc)
            validation_feedback = (
                "The previous response was not usable. "
                f"Return valid JSON matching the required schema. Error: {exc}"
            )
            logger.warning(
                "Skill Extraction attempt %d failed: %s", attempt, exc
            )
            if attempt >= MAX_JSON_ATTEMPTS:
                break
            continue
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            validation_feedback = (
                "The previous call failed. Return valid JSON only. "
                f"Error: {exc}"
            )
            logger.warning(
                "Skill Extraction attempt %d raised: %s", attempt, exc
            )
            if attempt >= MAX_JSON_ATTEMPTS:
                break
            continue

        errors = _validate_extraction_result(raw, snapshot)
        if not errors:
            return raw

        last_error = "; ".join(errors)
        validation_feedback = (
            "The previous Skill Extraction response failed validation:\n"
            + "\n".join(f"- {e}" for e in errors)
        )
        if attempt >= MAX_CONTENT_ATTEMPTS:
            break

    raise ValidationRetryExhausted(
        f"Skill Extraction Agent did not return a valid response after "
        f"bounded retries: {last_error}"
    )


def _validate_extraction_result(
    result: Any, snapshot: SchemaSnapshot
) -> list[str]:
    if not isinstance(result, dict):
        return ["Skill Extraction response is not a JSON object."]

    status = result.get("status")
    if status == "error":
        if not result.get("error_code"):
            return ["error response is missing error_code."]
        return []

    if status != "success":
        return [
            f"Unexpected status '{status}'. Expected 'success' or 'error'."
        ]

    errors: list[str] = []
    for key in ("required_skills", "preferred_skills", "proposed_skills"):
        if not isinstance(result.get(key), list):
            errors.append(f"{key} must be an array.")

    service_type = str(result.get("service_type") or "").strip()
    if not service_type:
        errors.append("service_type is required.")
    else:
        node = snapshot.get_taxonomy(slug=service_type, name=service_type)
        if node is None or node.entry_type != "service_type":
            errors.append(
                f"service_type '{service_type}' is not an approved taxonomy entry."
            )

    if errors:
        return errors

    # required/preferred may only reference skills already on this service type.
    for key in ("required_skills", "preferred_skills"):
        for index, skill in enumerate(result.get(key) or []):
            if not isinstance(skill, str) or not skill.strip():
                errors.append(f"{key}[{index}] must be a non-empty string.")
                continue
            if snapshot.find_related_skill(service_type, skill) is None:
                errors.append(
                    f"{key}[{index}] '{skill}' is not in related_skills "
                    f"for '{service_type}'. Propose it via proposed_skills."
                )

    for index, item in enumerate(result.get("proposed_skills") or []):
        if not isinstance(item, dict):
            errors.append(f"proposed_skills[{index}] must be an object.")
            continue
        if not str(item.get("skill") or "").strip():
            errors.append(f"proposed_skills[{index}] is missing 'skill'.")
        requirement = str(item.get("requirement") or "").lower()
        if requirement and requirement not in {"required", "preferred"}:
            errors.append(
                f"proposed_skills[{index}].requirement must be "
                "'required' or 'preferred'."
            )

    # No overlap between required and preferred.
    required_norm = {
        str(s).strip().lower()
        for s in (result.get("required_skills") or [])
        if isinstance(s, str)
    }
    for skill in result.get("preferred_skills") or []:
        if isinstance(skill, str) and skill.strip().lower() in required_norm:
            errors.append(
                f"Skill '{skill}' appears in both required_skills and "
                "preferred_skills. Required takes precedence; remove it from "
                "preferred_skills."
            )

    return errors


def _run_refinement_until_valid(
    *,
    refine_fn: RefineFn,
    snapshot: SchemaSnapshot,
    workflow_stage: str,
    customer_message: str,
    current_request: dict[str, Any],
    parameter_registry: str,
    service_taxonomy: str,
    approval_mappings: list[dict[str, Any]],
    current_datetime: str,
    timezone: str,
) -> dict[str, Any]:
    validation_feedback: str | None = None
    last_error = "Refinement Agent returned an invalid response."

    for attempt in range(1, max(MAX_JSON_ATTEMPTS, MAX_CONTENT_ATTEMPTS) + 1):
        payload = {
            "workflow_stage": workflow_stage,
            "customer_message": customer_message,
            "current_request": current_request,
            "parameter_registry": parameter_registry,
            "service_taxonomy": service_taxonomy,
            "approval_mappings": approval_mappings,
            "current_datetime": current_datetime,
            "timezone": timezone,
        }
        if validation_feedback:
            payload["validation_feedback"] = validation_feedback

        try:
            raw = refine_fn(payload)
        except RefinementAgentError as exc:
            last_error = str(exc)
            validation_feedback = (
                "The previous response was not usable. "
                f"Return valid JSON matching the required schema. Error: {exc}"
            )
            logger.warning(
                "Refinement Agent attempt %d failed: %s", attempt, exc
            )
            if attempt >= MAX_JSON_ATTEMPTS:
                break
            continue
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            validation_feedback = (
                "The previous call failed. Return valid JSON only. "
                f"Error: {exc}"
            )
            logger.warning(
                "Refinement Agent attempt %d raised: %s", attempt, exc
            )
            if attempt >= MAX_JSON_ATTEMPTS:
                break
            continue

        try:
            parsed = validate_json_structure(raw)
        except ResponseValidationError as exc:
            last_error = str(exc)
            validation_feedback = format_validation_feedback(exc.errors)
            if attempt >= MAX_JSON_ATTEMPTS:
                break
            continue

        if parsed.get("status") == "approval_required":
            try:
                validate_approval_payload(parsed)
            except ResponseValidationError as exc:
                last_error = str(exc)
                validation_feedback = format_validation_feedback(exc.errors)
                if attempt >= MAX_CONTENT_ATTEMPTS:
                    break
                continue
            return parsed

        try:
            validate_success_content(parsed, snapshot)
        except ResponseValidationError as exc:
            last_error = str(exc)
            validation_feedback = format_validation_feedback(exc.errors)
            if attempt >= MAX_CONTENT_ATTEMPTS:
                break
            continue

        return parsed

    raise ValidationRetryExhausted(
        f"Refinement Agent did not return a valid response after bounded "
        f"retries: {last_error}"
    )


def _merge_mappings(
    existing: list[dict[str, Any]], incoming: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    merged = list(existing)
    seen = {
        (
            item.get("proposed_key"),
            item.get("proposed_entry"),
            item.get("maps_to"),
            item.get("action"),
        )
        for item in existing
    }
    for item in incoming:
        fingerprint = (
            item.get("proposed_key"),
            item.get("proposed_entry"),
            item.get("maps_to"),
            item.get("action"),
        )
        if fingerprint in seen:
            continue
        merged.append(item)
        seen.add(fingerprint)
    return merged

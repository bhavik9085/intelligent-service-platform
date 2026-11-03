"""
Review structuring workflow orchestrator.

Loads agent context, calls the Review Structuring Agent, validates every
response, handles approval_required via Review Aspect Approval /
parameter_keys registration, persists successful aspects into
provider_review_aspects, then returns a validated success (or agent error)
response.
"""

from __future__ import annotations

import logging
from typing import Any, Callable

from supabase import Client

from agents.review_aspects_approval_agent import (
    ReviewAspectsApprovalAgentError,
    run_review_aspects_approval_agent,
)
from agents.review_structuring_agent import (
    ReviewStructuringAgentError,
    run_review_structuring_agent,
)
from context.manager import (
    get_context,
    refresh_context,
    refresh_review_aspect_counts,
)
from workflow.errors import (
    ApprovalCycleExhausted,
    ClientStateError,
    SchemaRegistrationError,
    ValidationRetryExhausted,
    WorkflowError,
)
from workflow.limits import MAX_APPROVAL_CYCLES, MAX_CONTENT_ATTEMPTS, MAX_JSON_ATTEMPTS
from workflow.review_aspects_approval import process_proposed_aspects
from workflow.review_aspects_store import store_review_aspects
from workflow.review_structuring_validator import (
    ReviewStructuringValidationError,
    format_review_structuring_feedback,
    proposal_fingerprint,
    validate_approval_payload,
    validate_error_payload,
    validate_json_structure,
    validate_success_content,
)
from workflow.snapshot import SchemaSnapshot, load_snapshot

logger = logging.getLogger(__name__)

StructureFn = Callable[[dict[str, Any]], dict[str, Any]]
ApprovalFn = Callable[[dict[str, Any]], dict[str, Any]]


async def handle_review_structuring_request(
    client: Client,
    *,
    review_text: str,
    review_id: str | None = None,
    provider_id: str | None = None,
    rating: int | float | None = None,
    service_type: str | None = None,
    structure_fn: StructureFn | None = None,
    approval_fn: ApprovalFn | None = None,
) -> dict[str, Any]:
    """
    Execute the full review-structuring workflow.

    Returns a validated success response, or an agent error response when
    the model reports invalid input / processing failure.
    """
    if not review_text or not str(review_text).strip():
        raise ClientStateError("review_text is required.")

    if rating is not None:
        if not isinstance(rating, (int, float)) or isinstance(rating, bool):
            raise ClientStateError("rating must be a number from 1 to 5, or null.")
        if rating < 1 or rating > 5:
            raise ClientStateError("rating must be between 1 and 5 inclusive.")

    try:
        ctx = await get_context(client)
    except RuntimeError as exc:
        raise WorkflowError(str(exc), status_code=503) from exc

    if not (ctx.parameter_registry or "").strip():
        raise WorkflowError(
            "parameter_keys registry is unavailable. "
            "Ensure parameter_keys are populated before structuring reviews.",
            status_code=503,
        )

    snapshot = load_snapshot(client)
    structure = structure_fn or run_review_structuring_agent
    approve = approval_fn or run_review_aspects_approval_agent

    approval_mappings: list[dict[str, Any]] = []
    seen_proposals: set[tuple[str, ...]] = set()

    for cycle in range(1, MAX_APPROVAL_CYCLES + 1):
        response = _run_structuring_until_valid(
            structure_fn=structure,
            snapshot=snapshot,
            review_id=review_id,
            provider_id=provider_id,
            rating=rating,
            review_text=review_text,
            service_type=service_type,
            parameter_registry=ctx.parameter_registry,
            approval_mappings=approval_mappings,
        )

        status = response.get("status")

        if status == "success":
            try:
                stored = store_review_aspects(
                    client,
                    review_id=review_id or response.get("review_id"),
                    aspects=response.get("aspects") or [],
                )
            except ClientStateError:
                raise
            except SchemaRegistrationError as exc:
                raise WorkflowError(str(exc), status_code=502) from exc
            response = dict(response)
            response["aspects"] = [
                {
                    "aspect_key": row["aspect_key"],
                    "aspect_value": row.get("aspect_value"),
                    "sentiment": row["sentiment"],
                    "evidence_text": row["evidence_text"],
                    "confidence": row.get("confidence"),
                }
                for row in stored
            ]
            response["stored_aspect_count"] = len(stored)
            return response

        if status == "error":
            return response

        fingerprint = proposal_fingerprint(response)
        if fingerprint in seen_proposals:
            raise ApprovalCycleExhausted(
                "Repeated unresolved aspect proposals were detected. "
                "The Review Structuring Agent must use existing registered "
                "parameter keys or stop proposing the same unapproved keys."
            )
        seen_proposals.add(fingerprint)

        logger.info(
            "review structuring approval_required (cycle %d/%d); "
            "running review aspect approval.",
            cycle,
            MAX_APPROVAL_CYCLES,
        )

        try:
            new_mappings, schema_changed = process_proposed_aspects(
                client=client,
                snapshot=snapshot,
                approval_response=response,
                parameter_registry=ctx.parameter_registry,
                service_type=service_type,
                run_approval=approve,
            )
        except (
            ReviewAspectsApprovalAgentError,
            ReviewStructuringAgentError,
            SchemaRegistrationError,
        ) as exc:
            raise WorkflowError(str(exc), status_code=502) from exc

        approval_mappings = _merge_mappings(approval_mappings, new_mappings)

        if schema_changed:
            await refresh_context(client)
            ctx = await get_context(client)
            snapshot = load_snapshot(client)
        else:
            # Mappings may have changed without new parameter_keys rows.
            await refresh_review_aspect_counts(client)

    raise ApprovalCycleExhausted(
        f"Aspect approval did not produce a valid structured review after "
        f"{MAX_APPROVAL_CYCLES} cycles."
    )


def _run_structuring_until_valid(
    *,
    structure_fn: StructureFn,
    snapshot: SchemaSnapshot,
    review_id: str | None,
    provider_id: str | None,
    rating: int | float | None,
    review_text: str,
    service_type: str | None,
    parameter_registry: str,
    approval_mappings: list[dict[str, Any]],
    initial_feedback: str | None = None,
) -> dict[str, Any]:
    validation_feedback = initial_feedback
    last_error = "unknown validation failure"
    max_attempts = max(MAX_JSON_ATTEMPTS, MAX_CONTENT_ATTEMPTS)

    for attempt in range(1, max_attempts + 1):
        payload: dict[str, Any] = {
            "review_id": review_id,
            "provider_id": provider_id,
            "rating": rating,
            "review_text": review_text,
            "service_type": service_type,
            "parameter_registry": parameter_registry,
            "approval_mappings": approval_mappings,
        }
        if validation_feedback:
            payload["validation_feedback"] = validation_feedback

        try:
            raw = structure_fn(payload)
        except ReviewStructuringAgentError as exc:
            last_error = str(exc)
            validation_feedback = (
                "The previous response was not usable. "
                f"Return valid JSON matching the required schema. Error: {exc}"
            )
            logger.warning(
                "Review Structuring Agent attempt %d failed: %s", attempt, exc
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
                "Review Structuring Agent attempt %d raised: %s", attempt, exc
            )
            if attempt >= MAX_JSON_ATTEMPTS:
                break
            continue

        try:
            parsed = validate_json_structure(raw)
        except ReviewStructuringValidationError as exc:
            last_error = str(exc)
            validation_feedback = format_review_structuring_feedback(exc.errors)
            if attempt >= MAX_JSON_ATTEMPTS:
                break
            continue

        status = parsed.get("status")

        if status == "approval_required":
            try:
                validate_approval_payload(parsed)
            except ReviewStructuringValidationError as exc:
                last_error = str(exc)
                validation_feedback = format_review_structuring_feedback(
                    exc.errors
                )
                if attempt >= MAX_CONTENT_ATTEMPTS:
                    break
                continue
            return parsed

        if status == "error":
            try:
                validate_error_payload(parsed)
            except ReviewStructuringValidationError as exc:
                last_error = str(exc)
                validation_feedback = format_review_structuring_feedback(
                    exc.errors
                )
                if attempt >= MAX_CONTENT_ATTEMPTS:
                    break
                continue
            return parsed

        try:
            validate_success_content(
                parsed,
                snapshot,
                expected_review_id=review_id,
                expected_provider_id=provider_id,
                expected_rating=rating,
            )
        except ReviewStructuringValidationError as exc:
            last_error = str(exc)
            validation_feedback = format_review_structuring_feedback(exc.errors)
            if attempt >= MAX_CONTENT_ATTEMPTS:
                break
            continue

        return parsed

    raise ValidationRetryExhausted(
        f"Review Structuring Agent did not return a valid response after "
        f"bounded retries: {last_error}"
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

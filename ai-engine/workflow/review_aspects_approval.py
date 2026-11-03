"""Review aspect approval processing, parameter_keys registration, and mapping."""

from __future__ import annotations

import logging
import re
from typing import Any, Callable

from supabase import Client

from workflow.errors import SchemaRegistrationError, ValidationRetryExhausted
from workflow.limits import MAX_REVIEW_ATTEMPTS
from workflow.schema_approval import (
    _load_known_service_taxonomy_pairs,
    _register_parameter,
    persist_parameter_service_taxonomy_mappings,
    validate_service_taxonomy_mappings_shape,
)
from workflow.snapshot import SchemaSnapshot, as_list

logger = logging.getLogger(__name__)

ApprovalFn = Callable[[dict[str, Any]], dict[str, Any]]

_ALLOWED_DECISIONS = {
    "approve",
    "replace",
    "map_to_existing",
    "reject",
    "needs_clarification",
}
_ALLOWED_VALUE_TYPES = {"categorical", "boolean", "numeric"}
_VALUE_TYPE_TO_DATA_TYPE = {
    "categorical": "string",
    "boolean": "boolean",
    "numeric": "number",
}
_SNAKE_CASE_RE = re.compile(r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$")
_MAPPING_TABLE = "parameter_review_aspect_mapping"


def process_proposed_aspects(
    *,
    client: Client,
    snapshot: SchemaSnapshot,
    approval_response: dict[str, Any],
    parameter_registry: str,
    service_type: str | None,
    run_approval: ApprovalFn,
) -> tuple[list[dict[str, Any]], bool]:
    """
    Resolve approval_required aspect proposals.

    After each Review Aspect Approval response the backend:
    - validates approved aspect definitions
    - inserts new aspects into parameter_keys
    - validates maps_to_parameter_keys suggestions
    - inserts associations into parameter_review_aspect_mapping
    - validates service_taxonomy_mappings suggestions
    - inserts associations into parameter_service_taxonomy_mapping
    - ignores duplicate associations safely

    Returns
    -------
    mappings : list[dict]
        Backend-validated mappings for the next Review Structuring call.
    schema_changed : bool
        True when new parameter_keys rows were inserted.
    """
    proposed_aspects = [
        item
        for item in (approval_response.get("proposed_aspects") or [])
        if isinstance(item, dict)
    ]

    mappings: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []

    for proposal in proposed_aspects:
        key = str(proposal.get("aspect_key") or "").strip()
        existing = snapshot.get_parameter(key) if key else None
        if existing:
            mappings.append(
                {
                    "proposed_key": key,
                    "action": "replace",
                    "maps_to": existing.parameter_key,
                    "maps_to_existing": True,
                    "reason": "Exact match found in parameter_keys.",
                }
            )
        else:
            unresolved.append(proposal)

    schema_changed = False
    if not unresolved:
        return mappings, schema_changed

    existing_mappings = load_existing_mappings(client)
    review = _run_approval_with_retries(
        run_approval,
        {
            "proposed_aspects": unresolved,
            "existing_definitions": parameter_registry,
            "parameter_registry": parameter_registry,
            "existing_mappings": existing_mappings,
            "service_type": service_type,
        },
    )

    if review.get("status") == "error":
        raise SchemaRegistrationError(
            review.get("error")
            or "Review Aspect Approval Agent returned an error."
        )

    known_service_pairs = _load_known_service_taxonomy_pairs(client)
    key_mappings, keys_changed = _process_aspect_reviews(
        client,
        snapshot,
        review.get("aspect_reviews") or [],
        unresolved,
        existing_mappings,
        known_service_pairs=known_service_pairs,
    )
    mappings.extend(key_mappings)
    return mappings, keys_changed


def _run_approval_with_retries(
    run_approval: ApprovalFn, payload: dict[str, Any]
) -> dict[str, Any]:
    last_error = "Review Aspect Approval Agent returned an invalid response."
    attempt_payload = dict(payload)
    for attempt in range(1, MAX_REVIEW_ATTEMPTS + 1):
        try:
            result = run_approval(attempt_payload)
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            attempt_payload["validation_feedback"] = (
                "The previous Review Aspect Approval call failed. "
                "Return valid JSON with status=review_completed. "
                f"Error: {exc}"
            )
            logger.warning(
                "Review Aspect Approval attempt %d/%d failed: %s",
                attempt,
                MAX_REVIEW_ATTEMPTS,
                exc,
            )
            continue

        errors = _validate_review_shape(result)
        if not errors:
            return result
        last_error = "; ".join(errors)
        attempt_payload["validation_feedback"] = (
            "The previous Review Aspect Approval response failed validation:\n"
            + "\n".join(f"- {e}" for e in errors)
        )

    raise ValidationRetryExhausted(
        f"Review Aspect Approval Agent did not return a valid response: "
        f"{last_error}"
    )


def _validate_review_shape(result: Any) -> list[str]:
    if not isinstance(result, dict):
        return ["Approval response is not a JSON object."]

    status = result.get("status")
    if status == "error":
        if not str(result.get("error") or "").strip():
            return ["error response is missing 'error'."]
        return []

    if status != "review_completed":
        return [
            f"Unexpected review status '{status}'; expected 'review_completed'."
        ]

    reviews = result.get("aspect_reviews")
    if not isinstance(reviews, list):
        return ["aspect_reviews must be an array."]

    errors: list[str] = []
    for index, item in enumerate(reviews):
        if not isinstance(item, dict):
            errors.append(f"aspect_reviews[{index}] must be an object.")
            continue
        decision = str(item.get("decision") or "").strip().lower()
        if decision not in _ALLOWED_DECISIONS:
            errors.append(
                f"aspect_reviews[{index}].decision must be one of "
                f"{sorted(_ALLOWED_DECISIONS)}."
            )
            continue
        if decision in {"approve", "replace"}:
            approved = item.get("approved_aspect")
            if not isinstance(approved, dict):
                errors.append(
                    f"aspect_reviews[{index}] requires approved_aspect."
                )
            else:
                errors.extend(
                    _approved_aspect_shape_errors(
                        approved, prefix=f"aspect_reviews[{index}].approved_aspect"
                    )
                )
            suggested = item.get("maps_to_parameter_keys")
            if suggested is not None and not isinstance(suggested, list):
                errors.append(
                    f"aspect_reviews[{index}].maps_to_parameter_keys "
                    "must be an array when present."
                )
            errors.extend(
                validate_service_taxonomy_mappings_shape(
                    item.get("service_taxonomy_mappings"),
                    prefix=(
                        f"aspect_reviews[{index}].service_taxonomy_mappings"
                    ),
                    require_non_empty=True,
                )
            )
        else:
            stm = item.get("service_taxonomy_mappings")
            if stm is not None and not isinstance(stm, list):
                errors.append(
                    f"aspect_reviews[{index}].service_taxonomy_mappings "
                    "must be an array."
                )
            elif isinstance(stm, list) and stm:
                errors.append(
                    f"aspect_reviews[{index}].service_taxonomy_mappings "
                    f"must be [] when decision is '{decision}'."
                )
        if decision == "map_to_existing" and not str(
            item.get("maps_to_existing_aspect_key") or ""
        ).strip():
            errors.append(
                f"aspect_reviews[{index}] requires "
                "maps_to_existing_aspect_key."
            )
    return errors


def _approved_aspect_shape_errors(
    approved: dict[str, Any], *, prefix: str
) -> list[str]:
    errors: list[str] = []
    aspect_key = str(approved.get("aspect_key") or "").strip()
    if not aspect_key:
        errors.append(f"{prefix}.aspect_key is required.")
    elif not _SNAKE_CASE_RE.match(aspect_key):
        errors.append(
            f"{prefix}.aspect_key '{aspect_key}' must be lowercase snake_case."
        )

    value_type = str(approved.get("value_type") or "").strip().lower()
    if value_type not in _ALLOWED_VALUE_TYPES:
        errors.append(
            f"{prefix}.value_type must be one of {sorted(_ALLOWED_VALUE_TYPES)}."
        )

    allowed_values = approved.get("allowed_values")
    if not isinstance(allowed_values, list) or not allowed_values:
        errors.append(f"{prefix}.allowed_values must be a non-empty array.")

    value_definitions = approved.get("value_definitions")
    if not isinstance(value_definitions, dict):
        errors.append(f"{prefix}.value_definitions must be an object.")
    elif isinstance(allowed_values, list):
        missing = [
            str(value)
            for value in allowed_values
            if str(value) not in value_definitions
        ]
        if missing:
            errors.append(
                f"{prefix}.value_definitions missing keys for: {missing}."
            )

    description = str(approved.get("description") or "").strip()
    if not description:
        errors.append(f"{prefix}.description is required.")

    return errors


def _process_aspect_reviews(
    client: Client,
    snapshot: SchemaSnapshot,
    reviews: list[Any],
    original_proposals: list[dict[str, Any]],
    existing_mappings: list[dict[str, str]],
    *,
    known_service_pairs: set[tuple[str, str | None]] | None = None,
) -> tuple[list[dict[str, Any]], bool]:
    mappings: list[dict[str, Any]] = []
    changed = False
    service_pairs = (
        known_service_pairs if known_service_pairs is not None else set()
    )
    proposals_by_key = {
        str(item.get("aspect_key") or "").lower(): item
        for item in original_proposals
    }
    seen: set[str] = set()
    known_pairs = {
        (
            str(item.get("aspect_key") or "").strip().lower(),
            str(item.get("parameter_key") or "").strip().lower(),
        )
        for item in existing_mappings
        if item.get("aspect_key") and item.get("parameter_key")
    }

    for review in reviews:
        if not isinstance(review, dict):
            continue
        decision = str(review.get("decision") or "").strip().lower()
        proposed_key = str(review.get("proposed_aspect_key") or "").strip()
        key_lower = proposed_key.lower()
        if key_lower:
            seen.add(key_lower)
        original = proposals_by_key.get(key_lower, {})

        if decision in {"approve", "replace"}:
            result = _apply_approve_or_replace(
                client=client,
                snapshot=snapshot,
                review=review,
                original=original,
                proposed_key=proposed_key,
                corrected=(decision == "replace"),
                known_pairs=known_pairs,
                known_service_pairs=service_pairs,
            )
            changed = changed or bool(result.get("newly_registered"))
            mappings.append(result)
        elif decision == "map_to_existing":
            target = str(
                review.get("maps_to_existing_aspect_key") or ""
            ).strip()
            existing = snapshot.get_parameter(target) if target else None
            if existing is None:
                mappings.append(
                    {
                        "proposed_key": proposed_key
                        or original.get("aspect_key"),
                        "action": "reject",
                        "maps_to": None,
                        "reason": (
                            f"MAP_TO_EXISTING target '{target}' does not "
                            "exist in parameter_keys."
                        ),
                    }
                )
                continue
            mappings.append(
                {
                    "proposed_key": proposed_key or original.get("aspect_key"),
                    "action": "replace",
                    "maps_to": existing.parameter_key,
                    "maps_to_existing": True,
                    "reason": review.get("reason"),
                }
            )
        elif decision == "reject":
            mappings.append(
                {
                    "proposed_key": proposed_key or original.get("aspect_key"),
                    "action": "reject",
                    "maps_to": None,
                    "reason": review.get("reason")
                    or "Proposal was rejected and must not be used.",
                }
            )
        elif decision == "needs_clarification":
            mappings.append(
                {
                    "proposed_key": proposed_key or original.get("aspect_key"),
                    "action": "needs_clarification",
                    "maps_to": None,
                    "reason": review.get("reason")
                    or "Proposal requires clarification; do not register it.",
                }
            )
        else:
            mappings.append(
                {
                    "proposed_key": proposed_key,
                    "action": "reject",
                    "maps_to": None,
                    "reason": f"Unknown review decision '{decision}'.",
                }
            )

    for key, original in proposals_by_key.items():
        if key in seen:
            continue
        mappings.append(
            {
                "proposed_key": original.get("aspect_key"),
                "action": "reject",
                "maps_to": None,
                "reason": "Review Aspect Approval Agent did not return a decision.",
            }
        )

    return mappings, changed


def _apply_approve_or_replace(
    *,
    client: Client,
    snapshot: SchemaSnapshot,
    review: dict[str, Any],
    original: dict[str, Any],
    proposed_key: str,
    corrected: bool,
    known_pairs: set[tuple[str, str]],
    known_service_pairs: set[tuple[str, str | None]] | None = None,
) -> dict[str, Any]:
    approved = review.get("approved_aspect") or original
    if not isinstance(approved, dict):
        return {
            "proposed_key": proposed_key or original.get("aspect_key"),
            "action": "reject",
            "maps_to": None,
            "reason": "Missing approved_aspect definition.",
        }

    validation_errors = _approved_aspect_shape_errors(
        approved, prefix="approved_aspect"
    )
    if validation_errors:
        return {
            "proposed_key": proposed_key or original.get("aspect_key"),
            "action": "reject",
            "maps_to": None,
            "reason": "Invalid approved aspect definition: "
            + "; ".join(validation_errors),
        }

    definition = _aspect_to_parameter_definition(approved)
    inserted, registered_key = _register_parameter(
        client, snapshot, definition
    )

    accepted, skipped = _persist_parameter_mappings(
        client=client,
        snapshot=snapshot,
        aspect_key=registered_key,
        suggested_keys=review.get("maps_to_parameter_keys") or [],
        known_pairs=known_pairs,
    )
    service_pairs = (
        known_service_pairs if known_service_pairs is not None else set()
    )
    service_accepted, service_skipped = (
        persist_parameter_service_taxonomy_mappings(
            client=client,
            snapshot=snapshot,
            parameter_key=registered_key,
            suggestions=review.get("service_taxonomy_mappings") or [],
            known_pairs=service_pairs,
        )
    )

    result: dict[str, Any] = {
        "proposed_key": proposed_key or original.get("aspect_key"),
        "action": "approve",
        "maps_to": registered_key,
        "newly_registered": inserted,
        "mapped_parameter_keys": accepted,
        "skipped_parameter_mappings": skipped,
        "service_taxonomy_mappings": service_accepted,
        "skipped_service_taxonomy_mappings": service_skipped,
        "reason": review.get("reason"),
    }
    if corrected:
        result["corrected"] = True
    return result


def _persist_parameter_mappings(
    *,
    client: Client,
    snapshot: SchemaSnapshot,
    aspect_key: str,
    suggested_keys: Any,
    known_pairs: set[tuple[str, str]],
) -> tuple[list[str], list[dict[str, str]]]:
    """Validate and insert aspect→parameter associations; skip bad/duplicate safely."""
    accepted: list[str] = []
    skipped: list[dict[str, str]] = []

    if not isinstance(suggested_keys, list):
        return accepted, [
            {
                "parameter_key": "",
                "reason": "maps_to_parameter_keys was not an array.",
            }
        ]

    seen_in_batch: set[str] = set()
    aspect_lower = aspect_key.strip().lower()

    for raw in suggested_keys:
        target = str(raw or "").strip()
        if not target:
            skipped.append(
                {"parameter_key": "", "reason": "Empty mapping key ignored."}
            )
            continue

        target_lower = target.lower()
        if target_lower == aspect_lower:
            skipped.append(
                {
                    "parameter_key": target,
                    "reason": "Self-mapping is not allowed.",
                }
            )
            continue

        if target_lower in seen_in_batch:
            skipped.append(
                {
                    "parameter_key": target,
                    "reason": "Duplicate suggestion in maps_to_parameter_keys.",
                }
            )
            continue
        seen_in_batch.add(target_lower)

        existing = snapshot.get_parameter(target)
        if existing is None:
            skipped.append(
                {
                    "parameter_key": target,
                    "reason": "Key does not exist in parameter_keys.",
                }
            )
            continue

        canonical = existing.parameter_key
        pair = (aspect_lower, canonical.lower())
        if pair in known_pairs:
            skipped.append(
                {
                    "parameter_key": canonical,
                    "reason": "Association already exists; ignored.",
                }
            )
            continue

        inserted = _insert_mapping_row(client, aspect_key, canonical)
        if inserted:
            accepted.append(canonical)
            known_pairs.add(pair)
        else:
            # Insert conflict / already present — treat as safe ignore.
            known_pairs.add(pair)
            skipped.append(
                {
                    "parameter_key": canonical,
                    "reason": "Association already exists; ignored.",
                }
            )

    return accepted, skipped


def _insert_mapping_row(
    client: Client, aspect_key: str, parameter_key: str
) -> bool:
    row = {"aspect_key": aspect_key, "parameter_key": parameter_key}
    try:
        response = client.table(_MAPPING_TABLE).insert(row).execute()
        return bool(response.data)
    except Exception as exc:  # noqa: BLE001
        message = str(exc).lower()
        if (
            "duplicate" in message
            or "unique" in message
            or "already exists" in message
            or "conflict" in message
        ):
            logger.info(
                "Ignoring duplicate mapping %s -> %s.",
                aspect_key,
                parameter_key,
            )
            return False
        # Table may not exist yet in some environments; do not fail aspect registration.
        logger.warning(
            "Failed to insert mapping %s -> %s into %s: %s",
            aspect_key,
            parameter_key,
            _MAPPING_TABLE,
            exc,
        )
        return False


def load_existing_mappings(client: Client) -> list[dict[str, str]]:
    """Load aspect→parameter associations for agent input / duplicate checks."""
    try:
        response = (
            client.table(_MAPPING_TABLE)
            .select("aspect_key,parameter_key")
            .execute()
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "Could not load %s (table may be missing): %s",
            _MAPPING_TABLE,
            exc,
        )
        return []

    rows: list[dict[str, str]] = []
    for item in response.data or []:
        if not isinstance(item, dict):
            continue
        aspect_key = str(item.get("aspect_key") or "").strip()
        parameter_key = str(item.get("parameter_key") or "").strip()
        if aspect_key and parameter_key:
            rows.append(
                {"aspect_key": aspect_key, "parameter_key": parameter_key}
            )
    return rows


def _aspect_to_parameter_definition(aspect: dict[str, Any]) -> dict[str, Any]:
    """Map an approved aspect definition onto a parameter_keys row shape."""
    value_type = str(aspect.get("value_type") or "categorical").strip().lower()
    data_type = _VALUE_TYPE_TO_DATA_TYPE.get(value_type, "string")

    description = str(aspect.get("description") or "").strip()
    value_definitions = aspect.get("value_definitions")
    conditions = _value_definitions_as_conditions(value_definitions)

    if isinstance(value_definitions, dict) and value_definitions:
        defs_text = "; ".join(
            f"{key}: {value}"
            for key, value in value_definitions.items()
            if value is not None and str(value).strip()
        )
        if defs_text:
            if description:
                description = f"{description} Value definitions: {defs_text}"
            else:
                description = f"Value definitions: {defs_text}"

    return {
        "parameter_key": aspect.get("aspect_key") or aspect.get("parameter_key"),
        "description": description or aspect.get("description"),
        "data_type": data_type,
        "requirement_level": "optional",
        "allowed_values": as_list(aspect.get("allowed_values")),
        "related_terms": as_list(aspect.get("related_terms")),
        "conditions": conditions,
        "object_schema": None,
    }


def _value_definitions_as_conditions(value_definitions: Any) -> list[str] | None:
    if not isinstance(value_definitions, dict) or not value_definitions:
        return None
    conditions = [
        f"{key}: {value}"
        for key, value in value_definitions.items()
        if value is not None and str(value).strip()
    ]
    return conditions or None


__all__ = [
    "load_existing_mappings",
    "process_proposed_aspects",
]

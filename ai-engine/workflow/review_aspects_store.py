"""Persist structured review aspects into provider_review_aspects."""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from supabase import Client

from workflow.errors import ClientStateError, SchemaRegistrationError

logger = logging.getLogger(__name__)

_ALLOWED_SENTIMENTS = {"positive", "negative", "mixed", "neutral"}


def normalize_aspects_for_storage(
    review_id: str | None, aspects: list[Any]
) -> list[dict[str, Any]]:
    """
    Convert agent aspect objects into ``provider_review_aspects`` insert rows.

    Expected aspect fields (matching the table, excluding generated columns):
    ``aspect_key``, ``aspect_value``, ``sentiment``, ``evidence_text``,
    ``confidence``. Legacy agent field ``value`` is accepted as ``aspect_value``.
    """
    review_uuid = _require_review_uuid(review_id)
    return _aspects_to_rows(review_uuid, aspects)


def store_review_aspects(
    client: Client,
    *,
    review_id: str | None,
    aspects: list[Any],
) -> list[dict[str, Any]]:
    """
    Replace all aspect rows for a review with the structured agent output.

    Uses delete-then-insert so re-structuring a review does not leave stale
    aspect keys behind. Requires a real ``provider_reviews`` UUID.
    """
    rows = normalize_aspects_for_storage(review_id, aspects)
    review_uuid = rows[0]["review_id"] if rows else _require_review_uuid(review_id)

    try:
        client.table("provider_review_aspects").delete().eq(
            "review_id", review_uuid
        ).execute()
    except Exception as exc:  # noqa: BLE001
        raise SchemaRegistrationError(
            f"Failed to clear existing aspects for review '{review_uuid}': {exc}"
        ) from exc

    if not rows:
        logger.info(
            "No aspects to store for review '%s'; cleared existing rows.",
            review_uuid,
        )
        return []

    try:
        response = (
            client.table("provider_review_aspects").insert(rows).execute()
        )
    except Exception as exc:  # noqa: BLE001
        raise SchemaRegistrationError(
            f"Failed to store review aspects for '{review_uuid}': {exc}"
        ) from exc

    stored = list(response.data or [])
    if len(stored) != len(rows):
        raise SchemaRegistrationError(
            f"Expected to store {len(rows)} aspect(s) for review "
            f"'{review_uuid}', but insert returned {len(stored)}."
        )

    logger.info(
        "Stored %d aspect(s) for review '%s'.", len(stored), review_uuid
    )
    return stored


def _require_review_uuid(review_id: str | None) -> str:
    if review_id is None or not str(review_id).strip():
        raise ClientStateError(
            "review_id is required to store structured review aspects."
        )
    text = str(review_id).strip()
    try:
        return str(UUID(text))
    except ValueError as exc:
        raise ClientStateError(
            "review_id must be a valid UUID referencing provider_reviews."
        ) from exc


def _aspects_to_rows(
    review_id: str, aspects: list[Any]
) -> list[dict[str, Any]]:
    if not isinstance(aspects, list):
        raise SchemaRegistrationError("aspects must be an array.")

    rows: list[dict[str, Any]] = []
    seen: set[str] = set()

    for index, aspect in enumerate(aspects):
        if not isinstance(aspect, dict):
            raise SchemaRegistrationError(
                f"aspects[{index}] must be an object."
            )

        aspect_key = str(aspect.get("aspect_key") or "").strip()
        if not aspect_key:
            raise SchemaRegistrationError(
                f"aspects[{index}].aspect_key is required."
            )

        lowered = aspect_key.lower()
        if lowered in seen:
            raise SchemaRegistrationError(
                f"Duplicate aspect_key '{aspect_key}' cannot be stored."
            )
        seen.add(lowered)

        sentiment = str(aspect.get("sentiment") or "").strip().lower()
        if sentiment not in _ALLOWED_SENTIMENTS:
            raise SchemaRegistrationError(
                f"aspects[{index}].sentiment '{sentiment}' is invalid."
            )

        evidence = str(aspect.get("evidence_text") or "").strip()
        if not evidence:
            raise SchemaRegistrationError(
                f"aspects[{index}].evidence_text is required."
            )

        # Prefer table column name; accept legacy "value" from older prompts.
        raw_value = aspect.get("aspect_value", aspect.get("value"))
        aspect_value = None if raw_value is None else str(raw_value)

        confidence = aspect.get("confidence")
        if confidence is not None:
            if not isinstance(confidence, (int, float)) or isinstance(
                confidence, bool
            ):
                raise SchemaRegistrationError(
                    f"aspects[{index}].confidence must be a number or null."
                )
            confidence = float(confidence)
            if confidence < 0.0 or confidence > 1.0:
                raise SchemaRegistrationError(
                    f"aspects[{index}].confidence must be between 0 and 1."
                )

        rows.append(
            {
                "review_id": review_id,
                "aspect_key": aspect_key,
                "aspect_value": aspect_value,
                "sentiment": sentiment,
                "evidence_text": evidence,
                "confidence": confidence,
            }
        )

    return rows

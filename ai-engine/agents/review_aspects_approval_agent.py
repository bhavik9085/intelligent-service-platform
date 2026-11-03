"""
Review Aspect Approval Agent.

Reviews aspect definitions proposed by the Review Structuring Agent and
decides whether each should be approved, corrected, mapped to an existing
definition, rejected, or sent back for clarification.

This module never modifies the database.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from agents.input_format import (
    append_input_to_prompt,
    build_review_aspects_approval_input,
)
from agents.io_logger import log_agent_call
from agents.llm_client import complete_json_chat, get_model_in_use
from agents.prompts.review_aspects_approval_prompt import (
    REVIEW_ASPECTS_APPROVAL_SYSTEM_PROMPT,
)

logger = logging.getLogger(__name__)

_MAX_TOKENS = 4096
_TEMPERATURE = 0.1

_REQUIRED_KEYS = {"status", "aspect_reviews"}
_ALLOWED_DECISIONS = {
    "approve",
    "replace",
    "map_to_existing",
    "reject",
    "needs_clarification",
}
_ALLOWED_VALUE_TYPES = {"categorical", "boolean", "numeric"}


class ReviewAspectsApprovalAgentError(Exception):
    """Raised when the Review Aspect Approval Agent returns an unexpected response."""


def run_review_aspects_approval_agent(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Invoke the Review Aspect Approval Agent.

    Parameters
    ----------
    payload : dict
        Runtime input containing:
          - proposed_aspects (list[dict])
          - existing_definitions / parameter_registry (str)
          - existing_mappings (list[dict], optional aspect→parameter pairs)
          - service_type (str | None, optional)
          - validation_feedback (str, optional)
    """
    input_block = build_review_aspects_approval_input(payload)
    system_content = append_input_to_prompt(
        REVIEW_ASPECTS_APPROVAL_SYSTEM_PROMPT, input_block
    )
    messages = [{"role": "system", "content": system_content}]

    provider = get_model_in_use()
    try:
        raw_content = complete_json_chat(
            messages,
            max_tokens=_MAX_TOKENS,
            temperature=_TEMPERATURE,
        )
    except Exception as exc:
        log_agent_call(
            "ReviewAspectsApprovalAgent",
            messages=messages,
            output="",
            extra=f"{provider} API error: {exc}",
        )
        logger.error(
            "%s API error in ReviewAspectsApprovalAgent: %s", provider, exc
        )
        raise ReviewAspectsApprovalAgentError(
            f"{provider} API error: {exc}"
        ) from exc

    log_agent_call(
        "ReviewAspectsApprovalAgent", messages=messages, output=raw_content
    )

    parsed = _parse_and_validate(raw_content)
    logger.debug(
        "ReviewAspectsApprovalAgent response status: %s", parsed.get("status")
    )
    return parsed


def _parse_and_validate(raw: str) -> dict[str, Any]:
    try:
        data: dict = json.loads(raw)
    except json.JSONDecodeError as exc:
        logger.error(
            "ReviewAspectsApprovalAgent returned invalid JSON: %s", raw[:500]
        )
        raise ReviewAspectsApprovalAgentError(
            f"Agent returned invalid JSON: {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise ReviewAspectsApprovalAgentError(
            "Agent response is not a JSON object."
        )

    status = data.get("status", "")
    if status == "error":
        if not str(data.get("error") or "").strip():
            raise ReviewAspectsApprovalAgentError(
                "error response is missing 'error'."
            )
        return data

    if status != "review_completed":
        raise ReviewAspectsApprovalAgentError(
            f"Agent returned unexpected status: '{status}'. "
            "Expected 'review_completed' or 'error'."
        )

    missing = _REQUIRED_KEYS - data.keys()
    if missing:
        raise ReviewAspectsApprovalAgentError(
            f"Agent response is missing required keys: {sorted(missing)}"
        )

    reviews = data.get("aspect_reviews")
    if not isinstance(reviews, list):
        raise ReviewAspectsApprovalAgentError(
            "'aspect_reviews' must be a JSON array."
        )

    for index, item in enumerate(reviews):
        if not isinstance(item, dict):
            raise ReviewAspectsApprovalAgentError(
                f"aspect_reviews[{index}] must be a JSON object."
            )
        decision = str(item.get("decision") or "").strip().lower()
        if decision not in _ALLOWED_DECISIONS:
            raise ReviewAspectsApprovalAgentError(
                f"aspect_reviews[{index}] has invalid decision '{decision}'. "
                f"Allowed: {sorted(_ALLOWED_DECISIONS)}."
            )

        if decision in {"approve", "replace"}:
            approved = item.get("approved_aspect")
            if not isinstance(approved, dict):
                raise ReviewAspectsApprovalAgentError(
                    f"aspect_reviews[{index}] requires approved_aspect for "
                    f"decision '{decision}'."
                )
            aspect_key = str(approved.get("aspect_key") or "").strip()
            if not aspect_key:
                raise ReviewAspectsApprovalAgentError(
                    f"aspect_reviews[{index}].approved_aspect.aspect_key "
                    "is required."
                )
            value_type = str(approved.get("value_type") or "").strip().lower()
            if value_type not in _ALLOWED_VALUE_TYPES:
                raise ReviewAspectsApprovalAgentError(
                    f"aspect_reviews[{index}].approved_aspect.value_type "
                    f"'{value_type}' is invalid. Allowed: "
                    f"{sorted(_ALLOWED_VALUE_TYPES)}."
                )
            if not isinstance(approved.get("allowed_values"), list):
                raise ReviewAspectsApprovalAgentError(
                    f"aspect_reviews[{index}].approved_aspect.allowed_values "
                    "must be an array."
                )
            if not isinstance(approved.get("value_definitions"), dict):
                raise ReviewAspectsApprovalAgentError(
                    f"aspect_reviews[{index}].approved_aspect.value_definitions "
                    "must be an object."
                )

        if decision == "map_to_existing":
            mapped = str(item.get("maps_to_existing_aspect_key") or "").strip()
            if not mapped:
                raise ReviewAspectsApprovalAgentError(
                    f"aspect_reviews[{index}] requires "
                    "maps_to_existing_aspect_key for MAP_TO_EXISTING."
                )

    return data

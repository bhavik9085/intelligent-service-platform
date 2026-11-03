"""
Review Structuring Agent.

Converts one customer review into structured aspect-level evidence using the
parameter registry, or signals approval_required when new aspect definitions
are needed.

This module exposes a single public function:

    run_review_structuring_agent(payload: dict) -> dict

The function never modifies the database. It returns the JSON structure defined
in the system prompt (success, approval_required, or error).
"""

from __future__ import annotations

import json
import logging
from typing import Any

from agents.input_format import (
    append_input_to_prompt,
    build_review_structuring_input,
)
from agents.io_logger import log_agent_call
from agents.llm_client import complete_json_chat, get_model_in_use
from agents.prompts.review_structuring_prompt import (
    REVIEW_STRUCTURING_SYSTEM_PROMPT,
)

logger = logging.getLogger(__name__)

_MAX_TOKENS = 4096
_TEMPERATURE = 0.1

_SUCCESS_REQUIRED_KEYS = {
    "status",
    "review_id",
    "provider_id",
    "rating",
    "aspects",
}

_APPROVAL_REQUIRED_KEYS = {
    "status",
    "proposed_aspects",
}

_ERROR_REQUIRED_KEYS = {
    "status",
    "errors",
}

_ALLOWED_SENTIMENTS = {"positive", "negative", "mixed", "neutral"}


class ReviewStructuringAgentError(Exception):
    """Raised when the agent returns an unexpected or invalid response."""


def run_review_structuring_agent(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Invoke the Review Structuring Agent with the given runtime payload.

    Parameters
    ----------
    payload : dict
        Runtime input containing at minimum:
          - review_id (str | None)
          - provider_id (str | None)
          - rating (int | float | None)
          - review_text (str)
          - service_type (str | None, optional)
          - parameter_registry (str) — text representation of parameter_keys
          - approval_mappings (list, optional)
          - validation_feedback (str, optional)

    Returns
    -------
    dict
        Parsed JSON response. One of:
          - status == "success"
          - status == "approval_required" (with proposed_aspects)
          - status == "error"

    Raises
    ------
    ReviewStructuringAgentError
        If the LLM API fails, the response is not valid JSON, or required
        top-level keys / shapes are missing.
    """
    input_block = build_review_structuring_input(payload)
    system_content = append_input_to_prompt(
        REVIEW_STRUCTURING_SYSTEM_PROMPT, input_block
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
            "ReviewStructuringAgent",
            messages=messages,
            output="",
            extra=f"{provider} API error: {exc}",
        )
        logger.error("%s API error in ReviewStructuringAgent: %s", provider, exc)
        raise ReviewStructuringAgentError(f"{provider} API error: {exc}") from exc

    log_agent_call(
        "ReviewStructuringAgent", messages=messages, output=raw_content
    )

    parsed = _parse_and_validate(raw_content)
    logger.debug(
        "ReviewStructuringAgent response status: %s", parsed.get("status")
    )
    return parsed


def _parse_and_validate(raw: str) -> dict[str, Any]:
    try:
        data: dict = json.loads(raw)
    except json.JSONDecodeError as exc:
        logger.error(
            "ReviewStructuringAgent returned invalid JSON: %s", raw[:500]
        )
        raise ReviewStructuringAgentError(
            f"Agent returned invalid JSON: {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise ReviewStructuringAgentError("Agent response is not a JSON object.")

    status = data.get("status", "")

    if status == "approval_required":
        _check_keys(data, _APPROVAL_REQUIRED_KEYS, "approval_required")
        if not isinstance(data.get("proposed_aspects"), list):
            raise ReviewStructuringAgentError(
                "proposed_aspects must be a JSON array."
            )
        data.setdefault("proposed_aspects", [])
        return data

    if status == "error":
        _check_keys(data, _ERROR_REQUIRED_KEYS, "error")
        if not isinstance(data.get("errors"), list):
            raise ReviewStructuringAgentError("errors must be a JSON array.")
        return data

    if status == "success":
        _check_keys(data, _SUCCESS_REQUIRED_KEYS, "success")
        _validate_success_shape(data)
        return data

    raise ReviewStructuringAgentError(
        f"Agent returned unknown status: '{status}'. "
        "Expected 'success', 'approval_required', or 'error'."
    )


def _validate_success_shape(data: dict[str, Any]) -> None:
    aspects = data.get("aspects")
    if not isinstance(aspects, list):
        raise ReviewStructuringAgentError("aspects must be a JSON array.")

    rating = data.get("rating")
    if rating is not None and not isinstance(rating, (int, float)):
        raise ReviewStructuringAgentError(
            "rating must be a number or null."
        )

    for index, aspect in enumerate(aspects):
        if not isinstance(aspect, dict):
            raise ReviewStructuringAgentError(
                f"aspects[{index}] must be an object."
            )
        for field in ("aspect_key", "sentiment", "evidence_text", "confidence"):
            if field not in aspect:
                raise ReviewStructuringAgentError(
                    f"aspects[{index}] is missing '{field}'."
                )
        if not isinstance(aspect.get("aspect_key"), str) or not str(
            aspect.get("aspect_key") or ""
        ).strip():
            raise ReviewStructuringAgentError(
                f"aspects[{index}].aspect_key must be a non-empty string."
            )
        sentiment = aspect.get("sentiment")
        if sentiment not in _ALLOWED_SENTIMENTS:
            raise ReviewStructuringAgentError(
                f"aspects[{index}].sentiment must be one of "
                f"{sorted(_ALLOWED_SENTIMENTS)}."
            )
        if not isinstance(aspect.get("evidence_text"), str) or not str(
            aspect.get("evidence_text") or ""
        ).strip():
            raise ReviewStructuringAgentError(
                f"aspects[{index}].evidence_text must be a non-empty string."
            )
        confidence = aspect.get("confidence")
        if confidence is not None and not isinstance(confidence, (int, float)):
            raise ReviewStructuringAgentError(
                f"aspects[{index}].confidence must be a number or null."
            )


def _check_keys(data: dict, required: set[str], context: str) -> None:
    missing = required - data.keys()
    if missing:
        raise ReviewStructuringAgentError(
            f"Agent response (status={context}) is missing required keys: "
            f"{sorted(missing)}"
        )

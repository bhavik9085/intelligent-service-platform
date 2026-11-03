"""
Context-Aware Weight Generation Agent.

Assigns relative importance weights to eligible matching parameters based on
the latest structured request, matching roles, conversation history, and
review-aspect eligibility counts.

This module never modifies the database.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from agents.input_format import (
    append_input_to_prompt,
    build_context_aware_weight_generation_input,
)
from agents.io_logger import log_agent_call
from agents.llm_client import complete_json_chat, get_model_in_use
from agents.prompts.context_aware_weight_generation_prompt import (
    CONTEXT_AWARE_WEIGHT_GENERATION_SYSTEM_PROMPT,
)

logger = logging.getLogger(__name__)

_MAX_TOKENS = 2048
_TEMPERATURE = 0.1

_SUCCESS_REQUIRED_KEYS = {"status", "parameter_weights"}
_ERROR_REQUIRED_KEYS = {"status", "message"}


class ContextAwareWeightGenerationAgentError(Exception):
    """Raised when the weight generation agent returns an unexpected response."""


def run_context_aware_weight_generation_agent(
    payload: dict[str, Any],
) -> dict[str, Any]:
    """
    Invoke the Context-Aware Weight Generation Agent.

    Parameters
    ----------
    payload : dict
        Runtime input containing:
          - updated_request (dict) — latest structured request after refinement
          - matching_roles (dict) — constraint / preference / supporting_context
          - conversation_history (list) — chatHistory from the request draft
          - review_aspect_counts (str) — parameter_key:count text document
          - validation_feedback (str, optional)
    """
    input_block = build_context_aware_weight_generation_input(payload)
    system_content = append_input_to_prompt(
        CONTEXT_AWARE_WEIGHT_GENERATION_SYSTEM_PROMPT, input_block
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
            "ContextAwareWeightGenerationAgent",
            messages=messages,
            output="",
            extra=f"{provider} API error: {exc}",
        )
        logger.error(
            "%s API error in ContextAwareWeightGenerationAgent: %s",
            provider,
            exc,
        )
        raise ContextAwareWeightGenerationAgentError(
            f"{provider} API error: {exc}"
        ) from exc

    log_agent_call(
        "ContextAwareWeightGenerationAgent",
        messages=messages,
        output=raw_content,
    )

    parsed = _parse_and_validate(raw_content)
    logger.debug(
        "ContextAwareWeightGenerationAgent response status: %s",
        parsed.get("status"),
    )
    return parsed


def _parse_and_validate(raw: str) -> dict[str, Any]:
    try:
        data: dict = json.loads(raw)
    except json.JSONDecodeError as exc:
        logger.error(
            "ContextAwareWeightGenerationAgent returned invalid JSON: %s",
            raw[:500],
        )
        raise ContextAwareWeightGenerationAgentError(
            f"Agent returned invalid JSON: {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise ContextAwareWeightGenerationAgentError(
            "Agent response is not a JSON object."
        )

    status = data.get("status", "")
    if status == "error":
        missing = _ERROR_REQUIRED_KEYS - data.keys()
        if missing:
            raise ContextAwareWeightGenerationAgentError(
                f"error response is missing required keys: {sorted(missing)}"
            )
        if not str(data.get("message") or "").strip():
            raise ContextAwareWeightGenerationAgentError(
                "error response is missing 'message'."
            )
        return data

    if status != "success":
        raise ContextAwareWeightGenerationAgentError(
            f"Agent returned unexpected status: '{status}'. "
            "Expected 'success' or 'error'."
        )

    missing = _SUCCESS_REQUIRED_KEYS - data.keys()
    if missing:
        raise ContextAwareWeightGenerationAgentError(
            f"Agent response is missing required keys: {sorted(missing)}"
        )

    weights = data.get("parameter_weights")
    if not isinstance(weights, list):
        raise ContextAwareWeightGenerationAgentError(
            "'parameter_weights' must be a JSON array."
        )

    total = 0.0
    seen: set[str] = set()
    for index, item in enumerate(weights):
        if not isinstance(item, dict):
            raise ContextAwareWeightGenerationAgentError(
                f"parameter_weights[{index}] must be a JSON object."
            )
        key = str(item.get("parameter_key") or "").strip()
        if not key:
            raise ContextAwareWeightGenerationAgentError(
                f"parameter_weights[{index}].parameter_key is required."
            )
        if key in seen:
            raise ContextAwareWeightGenerationAgentError(
                f"parameter_weights contains duplicate key '{key}'."
            )
        seen.add(key)

        weight = item.get("weight")
        if not isinstance(weight, (int, float)) or isinstance(weight, bool):
            raise ContextAwareWeightGenerationAgentError(
                f"parameter_weights[{index}].weight must be a number."
            )
        if weight < 0:
            raise ContextAwareWeightGenerationAgentError(
                f"parameter_weights[{index}].weight must be non-negative."
            )
        total += float(weight)

        if not str(item.get("reason") or "").strip():
            raise ContextAwareWeightGenerationAgentError(
                f"parameter_weights[{index}].reason is required."
            )

    if weights and abs(total - 100.0) > 1e-6:
        raise ContextAwareWeightGenerationAgentError(
            f"parameter_weights must sum to exactly 100 (got {total})."
        )

    return data

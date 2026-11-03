"""
Request Refinement Agent.

Structures a customer's service request into a validated JSON object, asks
clarification questions, and signals when new schema entries are required.

This module exposes a single public function:

    run_refinement_agent(payload: dict) -> dict

The function never modifies the database directly. It returns the JSON
structure defined in the system prompt (either a normal response or an
approval_required response).
"""

import json
import logging
from typing import Any

from agents.input_format import append_input_to_prompt, build_refinement_input
from agents.io_logger import log_agent_call
from agents.llm_client import complete_json_chat, get_model_in_use
from agents.prompts.refinement_prompt import REFINEMENT_SYSTEM_PROMPT

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Model configuration
# ---------------------------------------------------------------------------

_MAX_TOKENS = 4096
_TEMPERATURE = 0.1  # Low temperature: structured, deterministic responses.

# ---------------------------------------------------------------------------
# Expected top-level keys for each response type
# ---------------------------------------------------------------------------

_NORMAL_REQUIRED_KEYS = {
    "status",
    "updated_request",
    "matching_roles",
    "field_assessment",
    "next_question",
    "ui_actions",
    "customer_priorities_asked",
    "redirect_to_skill_extractor",
    "refinement_status",
    "ready_for_customer_review",
}

_APPROVAL_REQUIRED_KEYS = {
    "status",
    "proposed_keys",
    "proposed_taxonomy_entries",
    "redirect_to_skill_extractor",
}

_APPROVAL_FORBIDDEN_KEYS = {
    "updated_request",
    "matching_roles",
    "field_assessment",
    "next_question",
    "ui_actions",
    "customer_priorities_asked",
    "refinement_status",
    "ready_for_customer_review",
}

_ALLOWED_MATCHING_ROLES = {
    "constraint",
    "preference",
    "context",
    "supporting_context",
    "not_applicable",
}

# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class RefinementAgentError(Exception):
    """Raised when the agent returns an unexpected or invalid response."""


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------


def run_refinement_agent(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Invoke the Request Refinement Agent with the given runtime payload.

    Parameters
    ----------
    payload : dict
        Runtime input containing at minimum:
          - workflow_stage (str)
          - customer_message (str)
          - current_request (dict, may be empty)
          - parameter_registry (str)   — text representation
          - service_taxonomy (str)     — text representation
          - approval_mappings (list, optional)
          - current_datetime (str)     — current UTC instant
          - timezone (str)             — browser IANA timezone

    Returns
    -------
    dict
        Parsed JSON response from the agent.  Either a normal response
        (status == "success") or an approval response
        (status == "approval_required").

    Raises
    ------
    RefinementAgentError
        If the LLM API returns an error, the response is not valid JSON,
        required top-level keys are missing, or a success response repeats
        the previous turn's next_question.
    """
    input_block = build_refinement_input(payload)
    system_content = append_input_to_prompt(REFINEMENT_SYSTEM_PROMPT, input_block)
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
            "RefinementAgent",
            messages=messages,
            output="",
            extra=f"{provider} API error: {exc}",
        )
        logger.error("%s API error in RefinementAgent: %s", provider, exc)
        raise RefinementAgentError(f"{provider} API error: {exc}") from exc

    log_agent_call("RefinementAgent", messages=messages, output=raw_content)

    previous = payload.get("current_request") or None
    parsed = _parse_and_validate(raw_content, previous=previous)
    logger.debug("RefinementAgent response status: %s", parsed.get("status"))
    return parsed


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _parse_and_validate(
    raw: str, *, previous: dict[str, Any] | None = None
) -> dict[str, Any]:
    """
    Parse the agent's raw text output as JSON and validate its structure.

    Raises
    ------
    RefinementAgentError
        If parsing fails, required keys are missing, or a success response
        repeats the previous turn's next_question.
    """
    try:
        data: dict = json.loads(raw)
    except json.JSONDecodeError as exc:
        logger.error("RefinementAgent returned invalid JSON: %s", raw[:500])
        raise RefinementAgentError(
            f"Agent returned invalid JSON: {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise RefinementAgentError("Agent response is not a JSON object.")

    status = data.get("status", "")

    if status == "approval_required":
        _check_keys(data, _APPROVAL_REQUIRED_KEYS, "approval_required")
        # Guarantee both arrays are always present.
        data.setdefault("proposed_keys", [])
        data.setdefault("proposed_taxonomy_entries", [])
        if not isinstance(data.get("redirect_to_skill_extractor"), bool):
            raise RefinementAgentError(
                "redirect_to_skill_extractor must be a boolean."
            )
        forbidden = sorted(_APPROVAL_FORBIDDEN_KEYS & data.keys())
        if forbidden:
            raise RefinementAgentError(
                "approval_required responses must not include normal "
                f"response fields: {forbidden}."
            )
    elif status == "success":
        _check_keys(data, _NORMAL_REQUIRED_KEYS, "success")
        _validate_ui_actions(data)
        _validate_matching_roles_shape(data)
        if not isinstance(data.get("customer_priorities_asked"), bool):
            raise RefinementAgentError(
                "customer_priorities_asked must be a boolean."
            )
        if not isinstance(data.get("redirect_to_skill_extractor"), bool):
            raise RefinementAgentError(
                "redirect_to_skill_extractor must be a boolean."
            )
        if not isinstance(data.get("ready_for_customer_review"), bool):
            raise RefinementAgentError(
                "ready_for_customer_review must be a boolean."
            )
        _reject_repeated_next_question(data, previous)
    else:
        raise RefinementAgentError(
            f"Agent returned unknown status: '{status}'. "
            "Expected 'success' or 'approval_required'."
        )

    return data


def _normalize_question(question: Any) -> str | None:
    if not isinstance(question, str):
        return None
    normalized = " ".join(question.split()).strip().lower()
    return normalized or None


def _validate_ui_actions(data: dict[str, Any]) -> None:
    ui_actions = data.get("ui_actions")
    if not isinstance(ui_actions, dict):
        raise RefinementAgentError("ui_actions must be an object.")
    if "show_location_picker" not in ui_actions:
        raise RefinementAgentError("ui_actions.show_location_picker is required.")
    if not isinstance(ui_actions.get("show_location_picker"), bool):
        raise RefinementAgentError(
            "ui_actions.show_location_picker must be a boolean."
        )


def _validate_matching_roles_shape(data: dict[str, Any]) -> None:
    matching_roles = data.get("matching_roles")
    if not isinstance(matching_roles, dict):
        raise RefinementAgentError("matching_roles must be an object.")
    for key, role in matching_roles.items():
        if not isinstance(key, str) or not key.strip():
            raise RefinementAgentError(
                "matching_roles keys must be non-empty parameter names."
            )
        if not isinstance(role, str) or role not in _ALLOWED_MATCHING_ROLES:
            raise RefinementAgentError(
                f"matching_roles['{key}'] must be one of "
                f"{sorted(_ALLOWED_MATCHING_ROLES)}."
            )


def _reject_repeated_next_question(
    data: dict[str, Any], previous: dict[str, Any] | None
) -> None:
    """
    Reject success responses that re-ask the previous turn's next_question.

    After a new customer message, repeating the prior question usually means
    the model ignored the latest input (common on retries after bad output).
    """
    if not isinstance(previous, dict) or not previous:
        return

    # Location-picker turns may legitimately re-prompt until the map is used.
    previous_ui = previous.get("ui_actions")
    if isinstance(previous_ui, dict) and previous_ui.get("show_location_picker"):
        return
    if previous.get("show_location_picker"):
        return

    prev_question = _normalize_question(
        (previous.get("next_question") or {}).get("question")
        if isinstance(previous.get("next_question"), dict)
        else None
    )
    if prev_question is None:
        return

    new_question = _normalize_question(
        (data.get("next_question") or {}).get("question")
        if isinstance(data.get("next_question"), dict)
        else None
    )
    if new_question is None:
        return

    if new_question == prev_question:
        raise RefinementAgentError(
            "Agent repeated the previous next_question. "
            "Incorporate the latest customer message and ask a new "
            "clarification question, or set next_question.question to null "
            "if refinement is complete."
        )


def _check_keys(
    data: dict, required: set[str], context: str
) -> None:
    missing = required - data.keys()
    if missing:
        raise RefinementAgentError(
            f"Agent response (status={context}) is missing required keys: "
            f"{sorted(missing)}"
        )

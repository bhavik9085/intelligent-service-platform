"""
Provider Capabilities Extraction Agent.

Converts a provider's free-text experience description into structured
service / skill experience data. May ask clarifying questions or request
taxonomy / skill approval. Never writes to the database.
"""

import json
import logging
from typing import Any

from agents.input_format import (
    append_input_to_prompt,
    build_provider_capabilities_input,
)
from agents.io_logger import log_agent_call
from agents.llm_client import complete_json_chat, get_model_in_use
from agents.prompts.provider_capabilities_extraction_prompt import (
    PROVIDER_CAPABILITIES_SYSTEM_PROMPT,
)

logger = logging.getLogger(__name__)

_MAX_TOKENS = 4096
_TEMPERATURE = 0.1

_NORMAL_REQUIRED_KEYS = {
    "status",
    "experience",
    "next_question",
}


class ProviderCapabilitiesAgentError(Exception):
    """Raised when the Provider Capabilities Agent returns an unexpected response."""


def run_provider_capabilities_agent(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Invoke the Provider Capabilities Extraction Agent.

    Expected payload keys:
      - provider_message
      - current_experience
      - service_taxonomy
      - approval_mappings
      - workflow_stage
      - validation_feedback (optional)
    """
    input_block = build_provider_capabilities_input(payload)
    system_content = append_input_to_prompt(
        PROVIDER_CAPABILITIES_SYSTEM_PROMPT, input_block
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
            "ProviderCapabilitiesAgent",
            messages=messages,
            output="",
            extra=f"{provider} API error: {exc}",
        )
        logger.error("%s API error in ProviderCapabilitiesAgent: %s", provider, exc)
        raise ProviderCapabilitiesAgentError(
            f"{provider} API error: {exc}"
        ) from exc

    log_agent_call(
        "ProviderCapabilitiesAgent", messages=messages, output=raw_content
    )

    parsed = _parse_and_validate(raw_content)
    logger.debug(
        "ProviderCapabilitiesAgent response status: %s", parsed.get("status")
    )
    return parsed


def _parse_and_validate(raw: str) -> dict[str, Any]:
    try:
        data: dict = json.loads(raw)
    except json.JSONDecodeError as exc:
        logger.error(
            "ProviderCapabilitiesAgent returned invalid JSON: %s", raw[:500]
        )
        raise ProviderCapabilitiesAgentError(
            f"Agent returned invalid JSON: {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise ProviderCapabilitiesAgentError("Agent response is not a JSON object.")

    status = data.get("status", "")
    if status == "approval_required":
        proposed_skills = data.get("proposed_skills")
        proposed_taxonomy = data.get("proposed_taxonomy_entries")
        has_skills = isinstance(proposed_skills, list) and len(proposed_skills) > 0
        has_taxonomy = (
            isinstance(proposed_taxonomy, list) and len(proposed_taxonomy) > 0
        )
        if has_skills and has_taxonomy:
            raise ProviderCapabilitiesAgentError(
                "approval_required must propose either skills or taxonomy "
                "entries, not both."
            )
        if not has_skills and not has_taxonomy:
            raise ProviderCapabilitiesAgentError(
                "approval_required must include non-empty proposed_skills "
                "or proposed_taxonomy_entries."
            )
        if has_skills and not isinstance(proposed_skills, list):
            raise ProviderCapabilitiesAgentError(
                "'proposed_skills' must be a JSON array."
            )
        if has_taxonomy and not isinstance(proposed_taxonomy, list):
            raise ProviderCapabilitiesAgentError(
                "'proposed_taxonomy_entries' must be a JSON array."
            )
        return data

    if status not in {"collecting", "ready_for_review"}:
        raise ProviderCapabilitiesAgentError(
            f"Agent returned unknown status: '{status}'. "
            "Expected 'collecting', 'ready_for_review', or 'approval_required'."
        )

    missing = _NORMAL_REQUIRED_KEYS - data.keys()
    if missing:
        raise ProviderCapabilitiesAgentError(
            f"Agent response is missing required keys: {sorted(missing)}"
        )

    if not isinstance(data.get("experience"), list):
        raise ProviderCapabilitiesAgentError("'experience' must be a JSON array.")

    # Normal responses must not carry skill proposals — those use approval_required.
    if data.get("proposed_skills"):
        raise ProviderCapabilitiesAgentError(
            "Normal responses must not include proposed_skills. "
            "Return approval_required when skills need approval."
        )

    return data

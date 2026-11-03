"""
Skill Extraction Agent.

Identifies required_skills and preferred_skills for a completed customer
request, and proposes new skills or service-skill associations that are not
yet approved for the requested service type.

This module never modifies the database.
"""

import json
import logging
from typing import Any

from agents.input_format import append_input_to_prompt, build_skill_extraction_input
from agents.io_logger import log_agent_call
from agents.llm_client import complete_json_chat, get_model_in_use
from agents.prompts.skill_extraction_prompt import SKILL_EXTRACTION_SYSTEM_PROMPT

logger = logging.getLogger(__name__)

_MAX_TOKENS = 4096
_TEMPERATURE = 0.1

_SUCCESS_REQUIRED_KEYS = {
    "status",
    "service_type",
    "required_skills",
    "preferred_skills",
    "proposed_skills",
    "proposed_skill_associations",
    "unresolved_skills",
}

_ERROR_REQUIRED_KEYS = {"status", "error_code", "message"}
_ARRAY_KEYS = (
    "required_skills",
    "preferred_skills",
    "proposed_skills",
    "proposed_skill_associations",
    "unresolved_skills",
)


class SkillExtractionAgentError(Exception):
    """Raised when the Skill Extraction Agent returns an unexpected response."""


def run_skill_extraction_agent(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Invoke the Skill Extraction Agent.

    Parameters
    ----------
    payload : dict
        Runtime input containing:
          - customer_request (dict)
          - customer_message (str, optional)
          - service_taxonomy (str) — skills-aware taxonomy text
          - skill_registry (str, optional)
          - trigger (str)
    """
    input_block = build_skill_extraction_input(payload)
    system_content = append_input_to_prompt(
        SKILL_EXTRACTION_SYSTEM_PROMPT, input_block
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
            "SkillExtractionAgent",
            messages=messages,
            output="",
            extra=f"{provider} API error: {exc}",
        )
        logger.error("%s API error in SkillExtractionAgent: %s", provider, exc)
        raise SkillExtractionAgentError(f"{provider} API error: {exc}") from exc

    log_agent_call("SkillExtractionAgent", messages=messages, output=raw_content)

    parsed = _parse_and_validate(raw_content)
    logger.debug("SkillExtractionAgent response status: %s", parsed.get("status"))
    return parsed


def _parse_and_validate(raw: str) -> dict[str, Any]:
    try:
        data: dict = json.loads(raw)
    except json.JSONDecodeError as exc:
        logger.error("SkillExtractionAgent returned invalid JSON: %s", raw[:500])
        raise SkillExtractionAgentError(
            f"Agent returned invalid JSON: {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise SkillExtractionAgentError("Agent response is not a JSON object.")

    status = data.get("status", "")
    if status == "error":
        missing = _ERROR_REQUIRED_KEYS - data.keys()
        if missing:
            raise SkillExtractionAgentError(
                f"Error response is missing required keys: {sorted(missing)}"
            )
        return data

    if status != "success":
        raise SkillExtractionAgentError(
            f"Agent returned unknown status: '{status}'. "
            "Expected 'success' or 'error'."
        )

    # Default optional arrays so older partial responses still parse.
    for key in (
        "proposed_skill_associations",
        "unresolved_skills",
    ):
        data.setdefault(key, [])

    missing = _SUCCESS_REQUIRED_KEYS - data.keys()
    if missing:
        raise SkillExtractionAgentError(
            f"Agent response is missing required keys: {sorted(missing)}"
        )

    for key in _ARRAY_KEYS:
        if not isinstance(data.get(key), list):
            raise SkillExtractionAgentError(f"'{key}' must be a JSON array.")

    return data

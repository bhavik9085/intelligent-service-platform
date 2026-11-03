"""
Skill Approval Agent.

Reviews skills and service-skill associations proposed by the Skill Extraction
Agent and decides whether each should reuse an existing skill, add an
association, add a new skill, or be rejected.

This module never modifies the database.
"""

import json
import logging
from typing import Any

from agents.input_format import append_input_to_prompt, build_skill_approval_input
from agents.io_logger import log_agent_call
from agents.llm_client import complete_json_chat, get_model_in_use
from agents.prompts.skill_approval_prompt import SKILL_APPROVAL_SYSTEM_PROMPT

logger = logging.getLogger(__name__)

_MAX_TOKENS = 4096
_TEMPERATURE = 0.1

_SUCCESS_REQUIRED_KEYS = {"status", "service_type", "decisions"}
_ERROR_REQUIRED_KEYS = {"status", "error_code", "message"}
_ALLOWED_DECISIONS = {
    "reuse_existing",
    "add_association",
    "add_new_skill",
    "reject",
}
_ALLOWED_PROPOSAL_TYPES = {"new_skill", "skill_association"}
# Legacy aliases accepted from older agent responses / callers.
_DECISION_ALIASES = {"add_new": "add_new_skill"}


class SkillApprovalAgentError(Exception):
    """Raised when the Skill Approval Agent returns an unexpected response."""


def run_skill_approval_agent(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Invoke the Skill Approval Agent.

    Parameters
    ----------
    payload : dict
        Runtime input containing:
          - service_type (str)
          - proposed_skills (list[dict])
          - proposed_skill_associations (list[dict], optional)
          - service_taxonomy (str) — skills-aware taxonomy text
          - skill_registry (str, optional)
          - customer_request (dict, optional)
    """
    input_block = build_skill_approval_input(payload)
    system_content = append_input_to_prompt(
        SKILL_APPROVAL_SYSTEM_PROMPT, input_block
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
            "SkillApprovalAgent",
            messages=messages,
            output="",
            extra=f"{provider} API error: {exc}",
        )
        logger.error("%s API error in SkillApprovalAgent: %s", provider, exc)
        raise SkillApprovalAgentError(f"{provider} API error: {exc}") from exc

    log_agent_call("SkillApprovalAgent", messages=messages, output=raw_content)

    parsed = _parse_and_validate(raw_content)
    logger.debug("SkillApprovalAgent response status: %s", parsed.get("status"))
    return parsed


def _parse_and_validate(raw: str) -> dict[str, Any]:
    try:
        data: dict = json.loads(raw)
    except json.JSONDecodeError as exc:
        logger.error("SkillApprovalAgent returned invalid JSON: %s", raw[:500])
        raise SkillApprovalAgentError(
            f"Agent returned invalid JSON: {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise SkillApprovalAgentError("Agent response is not a JSON object.")

    status = data.get("status", "")
    if status == "error":
        missing = _ERROR_REQUIRED_KEYS - data.keys()
        if missing:
            raise SkillApprovalAgentError(
                f"Error response is missing required keys: {sorted(missing)}"
            )
        return data

    if status != "success":
        raise SkillApprovalAgentError(
            f"Agent returned unknown status: '{status}'. "
            "Expected 'success' or 'error'."
        )

    missing = _SUCCESS_REQUIRED_KEYS - data.keys()
    if missing:
        raise SkillApprovalAgentError(
            f"Agent response is missing required keys: {sorted(missing)}"
        )

    decisions = data.get("decisions")
    if not isinstance(decisions, list):
        raise SkillApprovalAgentError("'decisions' must be a JSON array.")

    for index, item in enumerate(decisions):
        if not isinstance(item, dict):
            raise SkillApprovalAgentError(
                f"decisions[{index}] must be a JSON object."
            )
        raw_decision = str(item.get("decision") or "").lower()
        decision = _DECISION_ALIASES.get(raw_decision, raw_decision)
        if decision not in _ALLOWED_DECISIONS:
            raise SkillApprovalAgentError(
                f"decisions[{index}] has invalid decision '{raw_decision}'. "
                f"Allowed: {sorted(_ALLOWED_DECISIONS)}."
            )
        item["decision"] = decision

        proposal_type = str(item.get("proposal_type") or "").strip().lower()
        if proposal_type and proposal_type not in _ALLOWED_PROPOSAL_TYPES:
            raise SkillApprovalAgentError(
                f"decisions[{index}] has invalid proposal_type "
                f"'{proposal_type}'. Allowed: {sorted(_ALLOWED_PROPOSAL_TYPES)}."
            )

    return data

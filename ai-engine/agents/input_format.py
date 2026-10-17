"""Build the INPUT block appended to agent system prompts at call time."""

from __future__ import annotations

import json
from typing import Any

def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def build_refinement_input(payload: dict[str, Any]) -> str:
    """
    Runtime INPUT for the Request Refinement Agent.

    This is appended to the system prompt at call time.
    """
    current = payload.get("current_request")
    if not current:
        current_text = "empty"
    else:
        current_text = _json(current)

    mappings = payload.get("approval_mappings") or []
    mappings_text = _json(mappings) if mappings else ""

    lines = [
        "INPUT",
        f"- WORKFLOW_STAGE: {payload.get('workflow_stage', '')}",
        f"- CUSTOMER_MESSAGE: {payload.get('customer_message', '')}",
    ]
    current_datetime = payload.get("current_datetime") or ""
    browser_timezone = payload.get("timezone") or ""
    if current_datetime:
        lines.append(f"- CURRENT_DATETIME: {current_datetime}")
    if browser_timezone:
        lines.append(f"- TIMEZONE: {browser_timezone}")
        lines.append(
            "- TIMEZONE is the browser IANA timezone. It is not automatically "
            "the service location timezone. Set timing.timezone explicitly."
        )
    lines.extend(
        [
            "- CURRENT_REQUEST: " + current_text,
            "- PARAMETER_REGISTRY:",
            str(payload.get("parameter_registry") or ""),
            "- SERVICE_TAXONOMY:",
            str(payload.get("service_taxonomy") or ""),
            "- APPROVAL_MAPPINGS" + (f":\n{mappings_text}" if mappings_text else ""),
        ]
    )
    feedback = payload.get("validation_feedback")
    if feedback:
        lines.append(f"- VALIDATION_FEEDBACK: {feedback}")
    return "\n".join(lines).rstrip() + "\n"


def build_schema_review_input(payload: dict[str, Any]) -> str:
    """Runtime INPUT for the Schema Review Agent, appended to its prompt."""
    lines = [
        "INPUT",
        "- PARAMETER_REGISTRY:",
        str(payload.get("parameter_registry") or ""),
        "- SERVICE_TAXONOMY:",
        str(payload.get("service_taxonomy") or ""),
        "- PROPOSED_KEYS:",
        _json(payload.get("proposed_keys") or []),
        "- PROPOSED_TAXONOMY_ENTRIES:",
        _json(payload.get("proposed_taxonomy_entries") or []),
    ]
    feedback = payload.get("validation_feedback")
    if feedback:
        lines.append(f"- VALIDATION_FEEDBACK: {feedback}")
    return "\n".join(lines).rstrip() + "\n"


def build_skill_extraction_input(payload: dict[str, Any]) -> str:
    """Runtime INPUT for the Skill Extraction Agent."""
    lines = [
        "INPUT",
        f"- TRIGGER: {payload.get('trigger') or 'request_ready_for_review'}",
        "- CUSTOMER_REQUEST:",
        _json(payload.get("customer_request") or {}),
        f"- CUSTOMER_MESSAGE: {payload.get('customer_message') or ''}",
        "- SERVICE_TAXONOMY:",
        str(payload.get("service_taxonomy") or ""),
    ]
    feedback = payload.get("validation_feedback")
    if feedback:
        lines.append(f"- VALIDATION_FEEDBACK: {feedback}")
    return "\n".join(lines).rstrip() + "\n"


def build_skill_approval_input(payload: dict[str, Any]) -> str:
    """Runtime INPUT for the Skill Approval Agent."""
    lines = [
        "INPUT",
        f"- SERVICE_TYPE: {payload.get('service_type') or ''}",
        "- PROPOSED_SKILLS:",
        _json(payload.get("proposed_skills") or []),
        "- SERVICE_TAXONOMY:",
        str(payload.get("service_taxonomy") or ""),
    ]
    customer_request = payload.get("customer_request")
    if customer_request:
        lines.extend(["- CUSTOMER_REQUEST:", _json(customer_request)])
    feedback = payload.get("validation_feedback")
    if feedback:
        lines.append(f"- VALIDATION_FEEDBACK: {feedback}")
    return "\n".join(lines).rstrip() + "\n"


def append_input_to_prompt(system_prompt: str, input_block: str) -> str:
    return system_prompt.rstrip() + "\n\n" + input_block.lstrip() + "\n"

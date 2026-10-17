"""
Schema Review Agent.

Reviews parameter keys and taxonomy entries proposed by the Request
Refinement Agent.  Returns structured JSON review decisions — it never
modifies the database directly.

This module exposes a single public function:

    run_schema_review_agent(payload: dict) -> dict
"""

import json
import logging
from typing import Any

from agents.input_format import append_input_to_prompt, build_schema_review_input
from agents.io_logger import log_agent_call
from agents.llm_client import complete_json_chat, get_model_in_use
from agents.prompts.schema_review_prompt import SCHEMA_REVIEW_SYSTEM_PROMPT

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Model configuration
# ---------------------------------------------------------------------------

_MAX_TOKENS = 4096
_TEMPERATURE = 0.1

# ---------------------------------------------------------------------------
# Expected top-level keys
# ---------------------------------------------------------------------------

_REQUIRED_KEYS = {"status", "key_reviews", "taxonomy_reviews"}

# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class SchemaReviewAgentError(Exception):
    """Raised when the Schema Review Agent returns an unexpected response."""


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------


def run_schema_review_agent(payload: dict[str, Any]) -> dict[str, Any]:
    """
    Invoke the Schema Review Agent.

    Parameters
    ----------
    payload : dict
        Runtime input containing:
          - parameter_registry (str)      — text representation
          - service_taxonomy (str)        — text representation
          - proposed_keys (list[dict])    — keys from the Refinement Agent
          - proposed_taxonomy_entries (list[dict]) — entries from Refinement Agent

    Returns
    -------
    dict
        Parsed JSON review response with top-level keys:
        ``status``, ``key_reviews``, ``taxonomy_reviews``.

    Raises
    ------
    SchemaReviewAgentError
        If the LLM API returns an error, the response is not valid JSON,
        or required top-level keys are missing.
    """
    input_block = build_schema_review_input(payload)
    system_content = append_input_to_prompt(
        SCHEMA_REVIEW_SYSTEM_PROMPT, input_block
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
            "SchemaReviewAgent",
            messages=messages,
            output="",
            extra=f"{provider} API error: {exc}",
        )
        logger.error("%s API error in SchemaReviewAgent: %s", provider, exc)
        raise SchemaReviewAgentError(f"{provider} API error: {exc}") from exc

    log_agent_call("SchemaReviewAgent", messages=messages, output=raw_content)

    parsed = _parse_and_validate(raw_content)
    logger.debug("SchemaReviewAgent response status: %s", parsed.get("status"))
    return parsed


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _parse_and_validate(raw: str) -> dict[str, Any]:
    """
    Parse the agent's raw text output as JSON and validate its structure.

    Raises
    ------
    SchemaReviewAgentError
        If parsing fails or required keys are missing.
    """
    try:
        data: dict = json.loads(raw)
    except json.JSONDecodeError as exc:
        logger.error("SchemaReviewAgent returned invalid JSON: %s", raw[:500])
        raise SchemaReviewAgentError(
            f"Agent returned invalid JSON: {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise SchemaReviewAgentError("Agent response is not a JSON object.")

    missing = _REQUIRED_KEYS - data.keys()
    if missing:
        raise SchemaReviewAgentError(
            f"Agent response is missing required keys: {sorted(missing)}"
        )

    # Validate that status is review_completed.
    status = data.get("status", "")
    if status != "review_completed":
        raise SchemaReviewAgentError(
            f"Agent returned unexpected status: '{status}'. "
            "Expected 'review_completed'."
        )

    # Guarantee arrays are always lists.
    if not isinstance(data.get("key_reviews"), list):
        raise SchemaReviewAgentError(
            "'key_reviews' must be a JSON array."
        )
    if not isinstance(data.get("taxonomy_reviews"), list):
        raise SchemaReviewAgentError(
            "'taxonomy_reviews' must be a JSON array."
        )

    return data

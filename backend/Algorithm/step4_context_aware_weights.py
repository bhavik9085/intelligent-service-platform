"""
Step 4: Context-aware weight generation with DB caching.

After eligibility, load weights from service_request_matching_weights when
present. Call the Context-Aware Weight Generation Agent only when no row
exists for the request. Validated agent responses are persisted so matching
does not invoke the agent again for the same request.
"""

from __future__ import annotations

import hashlib
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

_AI_ENGINE_DIR = Path(__file__).resolve().parent.parent.parent / "ai-engine"
if str(_AI_ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(_AI_ENGINE_DIR))

PROMPT_VERSION = "1.0"
_WEIGHTS_TABLE = "service_request_matching_weights"


class WeightValidationError(ValueError):
    """Raised when parameter_weights fail backend validation."""


def run_context_aware_weight_generation(
    client: Any,
    *,
    service_request_id: str,
    matching_roles: Dict[str, str],
    chat_history: Optional[List[Dict[str, str]]] = None,
) -> Dict[str, Any]:
    """
    Return cached weights when available; otherwise call the agent, validate,
    and store. Never raises to the caller.
    """
    try:
        updated_request, roles = _load_request_inputs(
            client, service_request_id, matching_roles
        )
        signature = _input_signature(updated_request, roles)

        cached = _load_stored_weights(client, service_request_id)
        if cached is not None:
            return {
                "status": "success",
                "parameter_weights": cached,
                "source": "cached",
            }

        review_aspect_counts = _load_review_aspect_counts(client)
        from agents.context_aware_weight_generation_agent import (
            run_context_aware_weight_generation_agent,
        )

        history = _normalize_chat_history(chat_history)
        result = run_context_aware_weight_generation_agent(
            {
                "updated_request": updated_request,
                "matching_roles": roles,
                "conversation_history": history,
                "review_aspect_counts": review_aspect_counts,
            }
        )
        if not isinstance(result, dict):
            return {
                "status": "error",
                "message": "Weight agent returned a non-object response.",
                "source": "generated",
            }

        if result.get("status") != "success":
            payload = dict(result)
            payload.setdefault("source", "generated")
            return payload

        try:
            weights = validate_parameter_weights(result.get("parameter_weights"))
        except WeightValidationError as exc:
            return {
                "status": "error",
                "message": f"Weight response failed validation: {exc}",
                "source": "generated",
            }

        _store_weights(
            client,
            request_id=service_request_id,
            parameter_weights=weights,
            input_signature=signature,
            prompt_version=PROMPT_VERSION,
        )
        return {
            "status": "success",
            "parameter_weights": weights,
            "source": "generated",
        }
    except Exception as exc:
        logger.exception(
            "Context-aware weight generation failed for request %s: %s",
            service_request_id,
            exc,
        )
        return {
            "status": "error",
            "message": f"Weight generation failed: {exc}",
            "source": "generated",
        }


def validate_parameter_weights(raw: Any) -> List[Dict[str, Any]]:
    """
    Backend validation for agent (or cached) parameter_weights.

    Requires a list of {parameter_key, weight, reason} with unique keys,
    non-negative numeric weights, and total exactly 100 when non-empty.
    """
    if not isinstance(raw, list):
        raise WeightValidationError("'parameter_weights' must be a JSON array.")

    normalized: List[Dict[str, Any]] = []
    seen: set[str] = set()
    total = 0.0

    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise WeightValidationError(
                f"parameter_weights[{index}] must be a JSON object."
            )
        key = str(item.get("parameter_key") or "").strip()
        if not key:
            raise WeightValidationError(
                f"parameter_weights[{index}].parameter_key is required."
            )
        if key in seen:
            raise WeightValidationError(
                f"parameter_weights contains duplicate key '{key}'."
            )
        seen.add(key)

        weight = item.get("weight")
        if not isinstance(weight, (int, float)) or isinstance(weight, bool):
            raise WeightValidationError(
                f"parameter_weights[{index}].weight must be a number."
            )
        if weight < 0:
            raise WeightValidationError(
                f"parameter_weights[{index}].weight must be non-negative."
            )
        total += float(weight)

        reason = str(item.get("reason") or "").strip()
        if not reason:
            raise WeightValidationError(
                f"parameter_weights[{index}].reason is required."
            )

        normalized.append(
            {
                "parameter_key": key,
                "weight": float(weight) if not isinstance(weight, int) else weight,
                "reason": reason,
            }
        )

    if normalized and abs(total - 100.0) > 1e-6:
        raise WeightValidationError(
            f"parameter_weights must sum to exactly 100 (got {total})."
        )
    return normalized


def _load_stored_weights(
    client: Any, service_request_id: str
) -> Optional[List[Dict[str, Any]]]:
    try:
        response = (
            client.table(_WEIGHTS_TABLE)
            .select("parameter_weights")
            .eq("request_id", service_request_id)
            .limit(1)
            .execute()
        )
    except Exception as exc:
        logger.warning(
            "Failed to load matching weights for %s: %s",
            service_request_id,
            exc,
        )
        return None

    rows = getattr(response, "data", None) or []
    if not rows:
        return None

    try:
        return validate_parameter_weights(rows[0].get("parameter_weights"))
    except WeightValidationError as exc:
        logger.warning(
            "Stored matching weights for %s failed validation (%s); regenerating.",
            service_request_id,
            exc,
        )
        return None


def _store_weights(
    client: Any,
    *,
    request_id: str,
    parameter_weights: List[Dict[str, Any]],
    input_signature: str,
    prompt_version: str,
) -> None:
    now = datetime.now(timezone.utc).isoformat()
    row = {
        "request_id": request_id,
        "parameter_weights": parameter_weights,
        "input_signature": input_signature,
        "prompt_version": prompt_version,
        "updated_at": now,
    }
    try:
        (
            client.table(_WEIGHTS_TABLE)
            .upsert(row, on_conflict="request_id")
            .execute()
        )
    except TypeError:
        # Older supabase-py may not accept on_conflict kwarg the same way.
        client.table(_WEIGHTS_TABLE).upsert(row).execute()
    except Exception as exc:
        logger.exception(
            "Failed to persist matching weights for %s: %s", request_id, exc
        )
        raise


def _input_signature(
    updated_request: Dict[str, Any], matching_roles: Dict[str, str]
) -> str:
    payload = {
        "updated_request": updated_request or {},
        "matching_roles": matching_roles or {},
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _load_request_inputs(
    client: Any,
    service_request_id: str,
    matching_roles: Dict[str, str],
) -> Tuple[Dict[str, Any], Dict[str, str]]:
    response = (
        client.table("service_requests")
        .select("structured_request, parameters")
        .eq("id", service_request_id)
        .limit(1)
        .execute()
    )
    rows = getattr(response, "data", None) or []
    row = rows[0] if rows else {}

    structured = row.get("structured_request")
    if not isinstance(structured, dict):
        structured = {}

    updated = structured.get("updated_request")
    if not isinstance(updated, dict):
        parameters = row.get("parameters")
        updated = {
            "parameters": parameters if isinstance(parameters, dict) else {},
        }

    roles = matching_roles or {}
    if not roles:
        raw_roles = structured.get("matching_roles")
        if isinstance(raw_roles, dict):
            roles = {str(k): str(v) for k, v in raw_roles.items()}

    return updated, roles


def _load_review_aspect_counts(client: Any) -> str:
    try:
        from context.generator import (
            REVIEW_ASPECT_COUNTS_CONTEXT_ID,
            generate_review_aspect_counts,
        )
        from context.store import fetch_document

        doc = fetch_document(client, REVIEW_ASPECT_COUNTS_CONTEXT_ID)
        if doc and str(doc.content or "").strip():
            return str(doc.content)
        return generate_review_aspect_counts(client)
    except Exception as exc:
        logger.warning("Could not load review aspect counts: %s", exc)
        return ""


def _normalize_chat_history(
    chat_history: Optional[List[Dict[str, str]]],
) -> List[Dict[str, str]]:
    if not chat_history:
        return []
    normalized: List[Dict[str, str]] = []
    for item in chat_history:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "").strip()
        text = str(item.get("text") or item.get("content") or "").strip()
        if role or text:
            normalized.append({"role": role or "user", "text": text})
    return normalized

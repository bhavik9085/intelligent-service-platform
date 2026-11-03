"""
Persist a customer-confirmed refinement payload into service_requests.

The live refinement chat keeps state in browser localStorage. Before matching
starts, the confirmed structured request must exist as a service_requests row
so Step 1 can load it by id.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def _parameter_value(parameters: Dict[str, Any], key: str) -> Any:
    entry = parameters.get(key)
    if isinstance(entry, dict) and "value" in entry:
        return entry.get("value")
    return entry


def _as_scored_skills(value: Any) -> List[Dict[str, Any]]:
    """Persist skills as [{skill, relevance_score, reason}]."""
    if not isinstance(value, list):
        return []
    skills: List[Dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        skill = str(item.get("skill") or "").strip()
        if not skill:
            continue
        try:
            score = int(round(float(item.get("relevance_score"))))
        except (TypeError, ValueError):
            continue
        if score < 0 or score > 100:
            continue
        entry: Dict[str, Any] = {
            "skill": skill,
            "relevance_score": score,
        }
        reason = str(item.get("reason") or "").strip()
        if reason:
            entry["reason"] = reason
        skills.append(entry)
    return skills


def _as_optional_float(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def build_service_request_row(
    *,
    customer_id: str,
    raw_description: str,
    previous_response: Dict[str, Any],
) -> Dict[str, Any]:
    """Map a RefinementSuccess payload to service_requests columns."""
    updated = previous_response.get("updated_request") or {}
    parameters = updated.get("parameters") if isinstance(updated, dict) else {}
    if not isinstance(parameters, dict):
        parameters = {}

    service_specific = (
        updated.get("service_specific_details") if isinstance(updated, dict) else {}
    )
    if not isinstance(service_specific, dict):
        service_specific = {}

    service_type_raw = _parameter_value(parameters, "service_type")
    service_type = (
        str(service_type_raw).strip()
        if isinstance(service_type_raw, str) and service_type_raw.strip()
        else None
    )

    location = _parameter_value(parameters, "location")
    latitude = None
    longitude = None
    if isinstance(location, dict):
        latitude = _as_optional_float(location.get("latitude"))
        longitude = _as_optional_float(location.get("longitude"))

    required_skills = _as_scored_skills(
        _parameter_value(parameters, "required_skills")
    )
    preferred_skills = _as_scored_skills(
        _parameter_value(parameters, "preferred_skills")
    )

    now = datetime.now(timezone.utc).isoformat()
    return {
        "customer_id": customer_id,
        "raw_description": raw_description.strip() or "Confirmed service request",
        "status": "ready_for_evaluation",
        "service_type": service_type,
        "parameters": parameters,
        "service_specific_details": service_specific,
        "required_skills": required_skills,
        "preferred_skills": preferred_skills,
        "latitude": latitude,
        "longitude": longitude,
        "structured_request": previous_response,
        "matching_status": "not_started",
        "updated_at": now,
    }


def persist_confirmed_request(
    client: Any,
    *,
    customer_id: str,
    raw_description: str,
    previous_response: Dict[str, Any],
) -> Dict[str, Any]:
    """Insert the confirmed request and return the created row."""
    row = build_service_request_row(
        customer_id=customer_id,
        raw_description=raw_description,
        previous_response=previous_response,
    )
    response = client.table("service_requests").insert(row).execute()
    data = getattr(response, "data", None) or []
    if not data:
        raise RuntimeError("Failed to persist confirmed service request.")
    return data[0]

"""Validate and apply customer-confirmed service location payloads."""

from __future__ import annotations

import copy
from typing import Any

from workflow.errors import ClientStateError

_IN_PERSON_DELIVERY = {"in_person", "hybrid"}
_REMOTE_DELIVERY = {"remote"}


def validate_location_payload(location: Any) -> dict[str, Any]:
    """
    Validate a client-supplied confirmed location object.

    Expected shape:
      {
        "latitude": number,
        "longitude": number,
        "address": string,
        "location_confirmed": true
      }
    """
    if location is None:
        raise ClientStateError("location payload is required when provided.")
    if not isinstance(location, dict):
        raise ClientStateError("location must be a JSON object.")

    missing = [
        key
        for key in ("latitude", "longitude", "address", "location_confirmed")
        if key not in location
    ]
    if missing:
        raise ClientStateError(
            f"location is missing required fields: {sorted(missing)}"
        )

    if location.get("location_confirmed") is not True:
        raise ClientStateError(
            "location.location_confirmed must be true for submitted locations."
        )

    latitude = location.get("latitude")
    longitude = location.get("longitude")
    if not isinstance(latitude, (int, float)) or isinstance(latitude, bool):
        raise ClientStateError("location.latitude must be a number.")
    if not isinstance(longitude, (int, float)) or isinstance(longitude, bool):
        raise ClientStateError("location.longitude must be a number.")
    if not -90 <= float(latitude) <= 90:
        raise ClientStateError("location.latitude must be between -90 and 90.")
    if not -180 <= float(longitude) <= 180:
        raise ClientStateError(
            "location.longitude must be between -180 and 180."
        )

    address = location.get("address")
    if not isinstance(address, str) or not address.strip():
        raise ClientStateError("location.address must be a non-empty string.")

    return {
        "latitude": float(latitude),
        "longitude": float(longitude),
        "address": address.strip(),
        "location_confirmed": True,
    }


def merge_confirmed_location(
    current_request: dict[str, Any], location: dict[str, Any]
) -> dict[str, Any]:
    """
    Inject a backend-validated location into the CURRENT_REQUEST payload
    the Refinement Agent receives.
    """
    request = copy.deepcopy(current_request) if current_request else {}
    updated = request.setdefault("updated_request", {})
    if not isinstance(updated, dict):
        updated = {}
        request["updated_request"] = updated
    parameters = updated.setdefault("parameters", {})
    if not isinstance(parameters, dict):
        parameters = {}
        updated["parameters"] = parameters

    parameters["location"] = {
        "value": location,
        "status": "collected",
    }
    return request


def split_parameter_entry(entry: Any) -> tuple[Any, str]:
    if isinstance(entry, dict) and "status" in entry:
        return entry.get("value"), str(entry.get("status"))
    if isinstance(entry, dict) and "value" in entry:
        return entry.get("value"), "collected"
    return entry, "collected"


def has_confirmed_location(parameters: dict[str, Any]) -> bool:
    entry = parameters.get("location")
    if entry is None:
        return False
    value, status = split_parameter_entry(entry)
    if status != "collected" or not isinstance(value, dict):
        return False
    if value.get("location_confirmed") is not True:
        return False
    latitude = value.get("latitude")
    longitude = value.get("longitude")
    address = value.get("address")
    if not isinstance(latitude, (int, float)) or isinstance(latitude, bool):
        return False
    if not isinstance(longitude, (int, float)) or isinstance(longitude, bool):
        return False
    if not isinstance(address, str) or not address.strip():
        return False
    return -90 <= float(latitude) <= 90 and -180 <= float(longitude) <= 180


def location_is_required(
    parameters: dict[str, Any], assessment: dict[str, Any] | None = None
) -> bool:
    """
    Determine whether a physical service location is still needed.

    Uses delivery_type when known, otherwise falls back to field assessment
    and the location parameter status.
    """
    loc_entry = parameters.get("location")
    if loc_entry is None:
        loc_status = "not_collected"
    else:
        _, loc_status = split_parameter_entry(loc_entry)
    if loc_status == "not_applicable":
        return False

    delivery_entry = parameters.get("delivery_type")
    if delivery_entry is not None:
        delivery_value, delivery_status = split_parameter_entry(delivery_entry)
        if delivery_status == "collected":
            delivery = str(delivery_value or "").strip().lower()
            if delivery in _REMOTE_DELIVERY:
                return False
            if delivery in _IN_PERSON_DELIVERY:
                return True

    assessment = assessment or {}
    for list_name in (
        "missing_mandatory",
        "missing_conditional",
        "missing_essential_information",
    ):
        values = assessment.get(list_name) or []
        if not isinstance(values, list):
            continue
        if any(str(item).lower() == "location" for item in values):
            return True

    # Agent requested the picker while location is still open-ended.
    return loc_status in {
        "not_collected",
        "needs_clarification",
        "unknown",
        "collected",
    }


def location_required_for_review(
    parameters: dict[str, Any], assessment: dict[str, Any] | None = None
) -> bool:
    """
    Stricter check used before ready_for_review.

    Unlike picker gating, this does not treat an unspecified location as
    required when delivery_type is still unknown.
    """
    if has_confirmed_location(parameters):
        return False

    loc_entry = parameters.get("location")
    if loc_entry is not None:
        _, loc_status = split_parameter_entry(loc_entry)
        if loc_status == "not_applicable":
            return False
        if loc_status == "collected":
            # Collected without confirmation is incomplete.
            return True

    delivery_entry = parameters.get("delivery_type")
    if delivery_entry is not None:
        delivery_value, delivery_status = split_parameter_entry(delivery_entry)
        if delivery_status == "collected":
            delivery = str(delivery_value or "").strip().lower()
            if delivery in _REMOTE_DELIVERY:
                return False
            if delivery in _IN_PERSON_DELIVERY:
                return True

    assessment = assessment or {}
    for list_name in (
        "missing_mandatory",
        "missing_conditional",
        "missing_essential_information",
    ):
        values = assessment.get(list_name) or []
        if not isinstance(values, list):
            continue
        if any(str(item).lower() == "location" for item in values):
            return True

    return False


def resolve_show_location_picker(response: dict[str, Any]) -> bool:
    """
    Gate the frontend map signal.

    The agent may request the picker; the backend only forwards the signal
    when location is required and a confirmed location is still missing.
    """
    ui_actions = response.get("ui_actions")
    if not isinstance(ui_actions, dict):
        return False
    if ui_actions.get("show_location_picker") is not True:
        return False

    updated = response.get("updated_request") or {}
    parameters = updated.get("parameters") or {}
    if not isinstance(parameters, dict):
        return False

    if has_confirmed_location(parameters):
        return False

    assessment = response.get("field_assessment") or {}
    if not isinstance(assessment, dict):
        assessment = {}

    return location_is_required(parameters, assessment)


def apply_location_ui_signal(response: dict[str, Any]) -> dict[str, Any]:
    """Set validated top-level and ui_actions show_location_picker flags."""
    show = resolve_show_location_picker(response)
    response["show_location_picker"] = show
    ui_actions = response.get("ui_actions")
    if not isinstance(ui_actions, dict):
        ui_actions = {}
        response["ui_actions"] = ui_actions
    ui_actions["show_location_picker"] = show
    return response

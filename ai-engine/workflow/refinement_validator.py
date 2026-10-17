"""Server-side JSON and content validation for Refinement Agent responses."""

from __future__ import annotations

from typing import Any

from workflow.location import has_confirmed_location, location_required_for_review
from workflow.snapshot import (
    DATA_TYPES,
    PARAMETER_STATUSES,
    ParameterDef,
    SchemaSnapshot,
)
from workflow.timing import validate_timing_object

_NORMAL_REQUIRED = {
    "status",
    "updated_request",
    "field_assessment",
    "next_question",
    "ui_actions",
    "redirect_to_skill_extractor",
    "refinement_status",
    "ready_for_customer_review",
}
_APPROVAL_REQUIRED = {"status", "proposed_keys", "proposed_taxonomy_entries"}
_FIELD_ASSESSMENT_KEYS = {
    "missing_mandatory",
    "missing_conditional",
    "missing_optional",
    "ambiguous_parameters",
    "missing_essential_information",
}
_ALLOWED_REFINEMENT_STATUS = {"refinement_in_progress", "ready_for_review"}


class ResponseValidationError(Exception):
    """One or more validation failures for an agent response."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__(format_validation_feedback(errors))


def format_validation_feedback(errors: list[str]) -> str:
    lines = [
        "The previous response failed backend validation. "
        "Return valid JSON that follows the required output schema and "
        "uses only registered parameter keys and taxonomy entries.",
        "Validation errors:",
    ]
    lines.extend(f"- {error}" for error in errors)
    return "\n".join(lines)


def validate_json_structure(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ResponseValidationError(["Agent response is not a JSON object."])

    status = data.get("status")
    if status == "approval_required":
        missing = _APPROVAL_REQUIRED - data.keys()
        if missing:
            raise ResponseValidationError(
                [
                    "approval_required response is missing required keys: "
                    f"{sorted(missing)}"
                ]
            )
        if not isinstance(data.get("proposed_keys"), list):
            raise ResponseValidationError(["proposed_keys must be an array."])
        if not isinstance(data.get("proposed_taxonomy_entries"), list):
            raise ResponseValidationError(
                ["proposed_taxonomy_entries must be an array."]
            )
        return data

    if status == "success":
        missing = _NORMAL_REQUIRED - data.keys()
        if missing:
            raise ResponseValidationError(
                [f"success response is missing required keys: {sorted(missing)}"]
            )
        _validate_success_shape(data)
        return data

    raise ResponseValidationError(
        [
            f"Unknown status '{status}'. Expected 'success' or 'approval_required'."
        ]
    )


def validate_success_content(
    data: dict[str, Any], snapshot: SchemaSnapshot
) -> None:
    errors: list[str] = []
    updated = data.get("updated_request") or {}
    parameters = updated.get("parameters") or {}
    if not isinstance(parameters, dict):
        raise ResponseValidationError(
            ["updated_request.parameters must be an object."]
        )

    for key, entry in parameters.items():
        definition = snapshot.get_parameter(key)
        if definition is None:
            errors.append(
                f"The parameter key '{key}' is not registered. "
                "Use an existing registered key or request schema approval "
                "if necessary."
            )
            continue
        errors.extend(_validate_parameter_entry(key, entry, definition, snapshot))

    assessment = data.get("field_assessment") or {}
    for list_name in _FIELD_ASSESSMENT_KEYS:
        values = assessment.get(list_name, [])
        if not isinstance(values, list):
            errors.append(f"field_assessment.{list_name} must be an array.")
            continue
        for item in values:
            if not isinstance(item, str):
                continue
            if list_name == "missing_essential_information":
                continue
            if snapshot.get_parameter(item) is None:
                errors.append(
                    f"field_assessment.{list_name} references unregistered "
                    f"parameter '{item}'."
                )

    refinement_status = data.get("refinement_status")
    if refinement_status not in _ALLOWED_REFINEMENT_STATUS:
        errors.append(
            "refinement_status must be 'refinement_in_progress' or "
            "'ready_for_review'."
        )

    if data.get("status") == "success" and refinement_status == "ready_for_review":
        missing_mandatory = assessment.get("missing_mandatory") or []
        if missing_mandatory:
            errors.append(
                "refinement_status is ready_for_review but missing_mandatory "
                f"is not empty: {missing_mandatory}."
            )
        if not _has_valid_timing_preference(parameters, snapshot):
            errors.append(
                "refinement_status is ready_for_review but timing does not "
                "contain a valid specific or flexible preference."
            )
        if location_required_for_review(parameters, assessment):
            errors.append(
                "refinement_status is ready_for_review but location is required "
                "and has not been customer-confirmed via the location picker."
            )

    if errors:
        raise ResponseValidationError(errors)


def validate_approval_payload(data: dict[str, Any]) -> None:
    errors: list[str] = []
    for index, item in enumerate(data.get("proposed_keys") or []):
        if not isinstance(item, dict):
            errors.append(f"proposed_keys[{index}] must be an object.")
            continue
        if not item.get("key"):
            errors.append(f"proposed_keys[{index}] is missing 'key'.")
    for index, item in enumerate(data.get("proposed_taxonomy_entries") or []):
        if not isinstance(item, dict):
            errors.append(
                f"proposed_taxonomy_entries[{index}] must be an object."
            )
            continue
        if not item.get("name") and not item.get("slug"):
            errors.append(
                f"proposed_taxonomy_entries[{index}] is missing 'name'."
            )
    if errors:
        raise ResponseValidationError(errors)


def _validate_success_shape(data: dict[str, Any]) -> None:
    errors: list[str] = []
    updated = data.get("updated_request")
    if not isinstance(updated, dict):
        errors.append("updated_request must be an object.")
    else:
        if "parameters" in updated and not isinstance(updated["parameters"], dict):
            errors.append("updated_request.parameters must be an object.")
        details = updated.get("service_specific_details", {})
        if details is not None and not isinstance(details, dict):
            errors.append(
                "updated_request.service_specific_details must be an object."
            )

    assessment = data.get("field_assessment")
    if not isinstance(assessment, dict):
        errors.append("field_assessment must be an object.")
    else:
        for key in _FIELD_ASSESSMENT_KEYS:
            if key in assessment and not isinstance(assessment[key], list):
                errors.append(f"field_assessment.{key} must be an array.")

    next_question = data.get("next_question")
    if not isinstance(next_question, dict):
        errors.append("next_question must be an object.")
    elif "question" not in next_question:
        errors.append("next_question.question is required.")
    elif next_question["question"] is not None and not isinstance(
        next_question["question"], str
    ):
        errors.append("next_question.question must be a string or null.")

    if data.get("refinement_status") not in _ALLOWED_REFINEMENT_STATUS:
        errors.append(
            "refinement_status must be 'refinement_in_progress' or "
            "'ready_for_review'."
        )

    if not isinstance(data.get("ready_for_customer_review"), bool):
        errors.append("ready_for_customer_review must be a boolean.")

    if not isinstance(data.get("redirect_to_skill_extractor"), bool):
        errors.append("redirect_to_skill_extractor must be a boolean.")

    ui_actions = data.get("ui_actions")
    if not isinstance(ui_actions, dict):
        errors.append("ui_actions must be an object.")
    elif "show_location_picker" not in ui_actions:
        errors.append("ui_actions.show_location_picker is required.")
    elif not isinstance(ui_actions.get("show_location_picker"), bool):
        errors.append("ui_actions.show_location_picker must be a boolean.")

    if errors:
        raise ResponseValidationError(errors)


def _validate_parameter_entry(
    key: str,
    entry: Any,
    definition: ParameterDef,
    snapshot: SchemaSnapshot,
) -> list[str]:
    errors: list[str] = []
    value, status = _split_entry(entry)
    if status not in PARAMETER_STATUSES:
        errors.append(
            f"Parameter '{key}' has invalid status '{status}'. "
            f"Allowed statuses: {sorted(PARAMETER_STATUSES)}."
        )
        return errors

    if status in {"not_collected", "unknown", "not_applicable"} and _is_empty_parameter_value(
        value
    ):
        return errors

    if status == "needs_clarification" and _is_empty_parameter_value(value):
        return errors

    # Incomplete location placeholders (null coords / unconfirmed) must not be
    # validated as collected location objects.
    if status != "collected" and _is_location(key, definition) and not (
        isinstance(value, dict) and value.get("location_confirmed") is True
    ):
        return errors

    errors.extend(_validate_value(key, value, definition, snapshot))
    return errors


def _is_empty_parameter_value(value: Any) -> bool:
    if value in (None, ""):
        return True
    if isinstance(value, list):
        return len(value) == 0
    if isinstance(value, dict):
        if not value:
            return True
        return all(
            item in (None, "", False)
            or (isinstance(item, (list, dict)) and not item)
            for item in value.values()
        )
    return False


def _split_entry(entry: Any) -> tuple[Any, str]:
    if isinstance(entry, dict) and "status" in entry:
        return entry.get("value"), str(entry.get("status"))
    if isinstance(entry, dict) and "value" in entry:
        return entry.get("value"), "collected"
    return entry, "collected"


def _validate_value(
    key: str,
    value: Any,
    definition: ParameterDef,
    snapshot: SchemaSnapshot,
) -> list[str]:
    errors: list[str] = []
    data_type = (definition.data_type or "").lower()

    if value is None:
        # Null values are fine mid-refinement. ready_for_review separately
        # requires a collected timing preference when applicable.
        return errors

    if _is_timing(key, definition):
        if not isinstance(value, dict):
            errors.append(
                "Parameter 'timing' must be an object matching its object_schema."
            )
            return errors
        errors.extend(validate_timing_object(value, definition))
        return errors

    if _is_location(key, definition):
        if not isinstance(value, dict):
            errors.append(
                "Parameter 'location' must be an object matching its object_schema."
            )
            return errors
        errors.extend(_validate_location_object(value))
        return errors

    if data_type == "string" and not isinstance(value, str):
        errors.append(
            f"Parameter '{key}' must be a string, got {type(value).__name__}."
        )
    elif data_type in {"number", "integer"}:
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            errors.append(
                f"Parameter '{key}' must be a number, got {type(value).__name__}."
            )
        elif data_type == "integer" and not isinstance(value, int):
            errors.append(f"Parameter '{key}' must be an integer.")
    elif data_type == "boolean" and not isinstance(value, bool):
        errors.append(f"Parameter '{key}' must be a boolean.")
    elif data_type == "array" and not isinstance(value, list):
        errors.append(f"Parameter '{key}' must be an array.")
    elif data_type == "object":
        if not isinstance(value, dict):
            errors.append(f"Parameter '{key}' must be an object.")
        else:
            errors.extend(_validate_object_fields(key, value, definition))

    allowed = definition.allowed_values or []
    if allowed and value is not None:
        allowed_norm = {str(item) for item in allowed}
        if data_type == "array" and isinstance(value, list):
            for item in value:
                if str(item) not in allowed_norm:
                    errors.append(
                        f"Parameter '{key}' contains disallowed value '{item}'. "
                        f"Allowed values: {allowed}."
                    )
        elif str(value) not in allowed_norm:
            errors.append(
                f"Parameter '{key}' value '{value}' is not in allowed values "
                f"{allowed}."
            )

    if key == "service_type" and isinstance(value, str):
        node = snapshot.get_taxonomy(slug=value, name=value)
        if node is None or node.entry_type != "service_type":
            errors.append(
                f"Service type '{value}' is not an approved taxonomy entry. "
                "Use an existing service type or request schema approval."
            )

    if definition.data_type and definition.data_type.lower() not in DATA_TYPES:
        # Registry itself is the source of truth; do not fail agent output
        # solely because of an unexpected registered type name.
        pass

    return errors


def _validate_object_fields(
    key: str, value: dict[str, Any], definition: ParameterDef
) -> list[str]:
    errors: list[str] = []
    schema = definition.object_schema or {}
    if not schema:
        return errors

    allowed_fields = set(schema.keys())
    extra = set(value.keys()) - allowed_fields
    if extra:
        errors.append(
            f"Parameter '{key}' contains unregistered object fields {sorted(extra)}. "
            f"Allowed fields: {sorted(allowed_fields)}."
        )
    return errors


def _is_timing(key: str, definition: ParameterDef) -> bool:
    return key.lower() == "timing" or definition.parameter_key.lower() == "timing"


def _is_location(key: str, definition: ParameterDef) -> bool:
    return key.lower() == "location" or definition.parameter_key.lower() == "location"


def _validate_location_object(value: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    latitude = value.get("latitude")
    longitude = value.get("longitude")
    address = value.get("address")
    confirmed = value.get("location_confirmed")

    if not isinstance(latitude, (int, float)) or isinstance(latitude, bool):
        errors.append("location.latitude must be a number.")
    elif not -90 <= float(latitude) <= 90:
        errors.append("location.latitude must be between -90 and 90.")

    if not isinstance(longitude, (int, float)) or isinstance(longitude, bool):
        errors.append("location.longitude must be a number.")
    elif not -180 <= float(longitude) <= 180:
        errors.append("location.longitude must be between -180 and 180.")

    if not isinstance(address, str) or not address.strip():
        errors.append("location.address must be a non-empty string.")

    if confirmed is not True:
        errors.append(
            "location.location_confirmed must be true for a collected location."
        )

    return errors


def _has_valid_timing_preference(
    parameters: dict[str, Any], snapshot: SchemaSnapshot
) -> bool:
    entry = None
    for key, value in parameters.items():
        if str(key).lower() == "timing":
            entry = value
            break
    if entry is None:
        return False

    definition = snapshot.get_parameter("timing")
    if definition is None:
        return False

    value, status = _split_entry(entry)
    if status != "collected":
        return False
    if not isinstance(value, dict):
        return False
    if value.get("timing_type") not in {"specific", "flexible"}:
        return False
    return not validate_timing_object(value, definition)


def proposal_fingerprint(data: dict[str, Any]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    keys = tuple(
        sorted(
            str(item.get("key", "")).lower()
            for item in data.get("proposed_keys") or []
            if isinstance(item, dict)
        )
    )
    taxonomy = tuple(
        sorted(
            str(item.get("name") or item.get("slug") or "").lower()
            for item in data.get("proposed_taxonomy_entries") or []
            if isinstance(item, dict)
        )
    )
    return keys, taxonomy

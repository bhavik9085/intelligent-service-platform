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
    "matching_roles",
    "field_assessment",
    "next_question",
    "ui_actions",
    "customer_priorities_asked",
    "redirect_to_skill_extractor",
    "refinement_status",
    "ready_for_customer_review",
}
_APPROVAL_REQUIRED = {
    "status",
    "proposed_keys",
    "proposed_taxonomy_entries",
    "redirect_to_skill_extractor",
}
# Normal-only fields that must not appear on approval_required responses.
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
_FIELD_ASSESSMENT_KEYS = {
    "missing_mandatory",
    "missing_conditional",
    "missing_optional",
    "ambiguous_parameters",
    "missing_essential_information",
}
_ALLOWED_REFINEMENT_STATUS = {"refinement_in_progress", "ready_for_review"}
_ALLOWED_MATCHING_ROLES = {
    "constraint",
    "preference",
    "context",
    "supporting_context",
    "not_applicable",
}
# Prompt Section 3: fixed roles when the parameter is included in matching_roles.
_FIXED_MATCHING_ROLES: dict[str, set[str]] = {
    "service_type": {"constraint"},
    "required_skills": {"constraint"},
    "preferred_skills": {"preference"},
    "delivery_type": {"constraint"},
    "experience_preferences": {"preference"},
    "provider_reputation_preference": {"preference"},
    "customer_priorities": {"preference"},
    "quality_expectations": {"preference"},
    "budget": {"preference"},
    "warranty_requirement": {"preference"},
    "materials_provided": {"constraint"},
    "access_constraints": {"constraint"},
    "urgency": {"context"},
    "service_description": {"supporting_context"},
    "problem_statement": {"supporting_context"},
    "requested_outcome": {"supporting_context"},
    "previous_attempts": {"supporting_context"},
}
# Prompt Section 3: context-dependent roles.
_CONDITIONAL_MATCHING_ROLES: dict[str, set[str]] = {
    "location": {"constraint", "not_applicable"},
    "timing": {"constraint", "preference"},
    "property_type": {"context", "not_applicable"},
}
_PROPOSED_KEY_FIELDS = (
    "key",
    "description",
    "data_type",
    "allowed_values",
    "requirement_level",
    "conditions",
    "reason",
)
_PROPOSED_TAXONOMY_FIELDS = ("entry_type", "name", "parent", "reason")
_PROVIDER_PREFERENCE_KEYS = (
    "experience_preferences",
    "provider_reputation_preference",
)
_PROVIDER_PREFERENCE_IMPORTANCE = {"low", "medium", "high"}
_PROVIDER_PREFERENCE_DIRECTION = {"maximize", "neutral", "minimize"}
_EXPERIENCE_PREFERENCE_KEY = "experience_preferences"
_REPUTATION_PREFERENCE_KEY = "provider_reputation_preference"
_CUSTOMER_PRIORITIES_KEY = "customer_priorities"
_NESTED_REGISTRY_MAP_KEYS = {
    _CUSTOMER_PRIORITIES_KEY,
}
_SERVICE_DURATION_KEY = "service_duration"
_SERVICE_DURATION_TYPES = {"part_time", "full_time", "fixed_duration"}
# Optional; absence must never block ready_for_review.
_OPTIONAL_READINESS_EXEMPT_KEYS = {"quality_expectations"}
# Exact keys/values that must not be used as a stand-in for ranking params.
_PROVIDER_PREFERENCE_STANDIN_TERMS = {
    "experience_preferences",
    "provider_reputation_preference",
    *_PROVIDER_PREFERENCE_IMPORTANCE,
    *_PROVIDER_PREFERENCE_DIRECTION,
}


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
        errors: list[str] = []
        if not isinstance(data.get("proposed_keys"), list):
            errors.append("proposed_keys must be an array.")
        if not isinstance(data.get("proposed_taxonomy_entries"), list):
            errors.append("proposed_taxonomy_entries must be an array.")
        if not isinstance(data.get("redirect_to_skill_extractor"), bool):
            errors.append("redirect_to_skill_extractor must be a boolean.")
        forbidden = sorted(_APPROVAL_FORBIDDEN_KEYS & data.keys())
        if forbidden:
            errors.append(
                "approval_required responses must not include normal response "
                f"fields: {forbidden}."
            )
        if errors:
            raise ResponseValidationError(errors)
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
    data: dict[str, Any],
    snapshot: SchemaSnapshot,
    *,
    previous: dict[str, Any] | None = None,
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
        if isinstance(entry, dict) and "matching_role" in entry:
            errors.append(
                f"Parameter '{key}' must not include matching_role. "
                "Return roles only in the top-level matching_roles object."
            )
        errors.extend(_validate_parameter_entry(key, entry, definition, snapshot))

    matching_roles = data.get("matching_roles")
    errors.extend(
        _validate_matching_roles_content(matching_roles, parameters, snapshot)
    )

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

    priorities_asked = data.get("customer_priorities_asked")
    if not isinstance(priorities_asked, bool):
        errors.append("customer_priorities_asked must be a boolean.")
    elif (
        isinstance(previous, dict)
        and previous.get("customer_priorities_asked") is True
        and priorities_asked is False
    ):
        errors.append(
            "customer_priorities_asked must stay true once set in "
            "CURRENT_REQUEST."
        )

    refinement_status = data.get("refinement_status")
    if refinement_status not in _ALLOWED_REFINEMENT_STATUS:
        errors.append(
            "refinement_status must be 'refinement_in_progress' or "
            "'ready_for_review'."
        )

    ready_flag = data.get("ready_for_customer_review")
    if isinstance(ready_flag, bool):
        if refinement_status == "ready_for_review" and not ready_flag:
            errors.append(
                "ready_for_customer_review must be true when "
                "refinement_status is ready_for_review."
            )
        if refinement_status == "refinement_in_progress" and ready_flag:
            errors.append(
                "ready_for_customer_review must be false when "
                "refinement_status is refinement_in_progress."
            )

    # redirect_to_skill_extractor is reconciled by the orchestrator based on
    # missing skills / skill-context changes; do not hard-require the model flag.

    if data.get("status") == "success" and refinement_status == "ready_for_review":
        errors.extend(
            _validate_ready_for_review(
                parameters,
                assessment,
                matching_roles,
                snapshot,
                customer_priorities_asked=priorities_asked,
                next_question=data.get("next_question"),
            )
        )

    if errors:
        raise ResponseValidationError(errors)


def _validate_ready_for_review(
    parameters: dict[str, Any],
    assessment: dict[str, Any],
    matching_roles: Any,
    snapshot: SchemaSnapshot,
    *,
    customer_priorities_asked: Any = None,
    next_question: Any = None,
) -> list[str]:
    """Enforce readiness rules from the refinement prompt."""
    errors: list[str] = []

    question = None
    if isinstance(next_question, dict):
        question = next_question.get("question")
    if isinstance(question, str) and question.strip():
        errors.append(
            "refinement_status is ready_for_review but next_question.question "
            "is not null. Finish asking before marking ready_for_review."
        )

    if customer_priorities_asked is not True:
        errors.append(
            "refinement_status is ready_for_review but "
            "customer_priorities_asked is not true."
        )

    missing_mandatory = [
        item
        for item in (assessment.get("missing_mandatory") or [])
        if isinstance(item, str)
        and item.lower() not in _OPTIONAL_READINESS_EXEMPT_KEYS
    ]
    if missing_mandatory:
        errors.append(
            "refinement_status is ready_for_review but missing_mandatory "
            f"is not empty: {missing_mandatory}."
        )

    missing_conditional = [
        item
        for item in (assessment.get("missing_conditional") or [])
        if isinstance(item, str)
    ]
    if missing_conditional:
        errors.append(
            "refinement_status is ready_for_review but missing_conditional "
            f"is not empty: {missing_conditional}. Applicable conditional "
            "requirements, including device_details or appliance_details "
            "when relevant, must be addressed before ready_for_review."
        )

    missing_essential = [
        item
        for item in (assessment.get("missing_essential_information") or [])
        if isinstance(item, str) and item.strip()
    ]
    if missing_essential:
        errors.append(
            "refinement_status is ready_for_review but "
            "missing_essential_information is not empty: "
            f"{missing_essential}. Dig into the job details before ready."
        )

    ambiguous = [
        item
        for item in (assessment.get("ambiguous_parameters") or [])
        if isinstance(item, str) and item.strip()
    ]
    if ambiguous:
        errors.append(
            "refinement_status is ready_for_review but ambiguous_parameters "
            f"is not empty: {ambiguous}."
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

    errors.extend(_validate_provider_preferences_for_review(parameters, snapshot))
    errors.extend(_validate_customer_priorities_for_review(parameters, snapshot))
    errors.extend(
        _validate_matching_roles_coverage(matching_roles, parameters, snapshot)
    )
    return errors


def _validate_provider_preferences_for_review(
    parameters: dict[str, Any], snapshot: SchemaSnapshot
) -> list[str]:
    """
    Require collected preference objects for registered provider-preference
    parameters. These must not be represented only via customer_priorities.
    """
    errors: list[str] = []
    for key in _PROVIDER_PREFERENCE_KEYS:
        definition = snapshot.get_parameter(key)
        if definition is None:
            continue

        entry = _find_parameter_entry(parameters, key)
        if entry is None:
            errors.append(
                f"refinement_status is ready_for_review but mandatory "
                f"provider preference '{key}' is missing. Collect a valid "
                f"preference object in '{key}' itself, not inside "
                "customer_priorities, or record an explicit skip as the "
                "neutral/medium default object."
            )
            continue

        value, status = _split_entry(entry)
        if status != "collected":
            errors.append(
                f"refinement_status is ready_for_review but '{key}' must be "
                f"collected. Received status={status!r}, value={value!r}."
            )
            continue
        errors.extend(_validate_provider_preference_object(key, value))
    return errors


def _validate_provider_preference_object(key: str, value: Any) -> list[str]:
    """Validate experience/reputation preference object shapes."""
    errors: list[str] = []
    key_lower = key.lower()
    if not isinstance(value, dict):
        return [
            f"Parameter '{key}' must be an object with direction/importance"
            + (", target" if key_lower == _EXPERIENCE_PREFERENCE_KEY else "")
            + f". Received {type(value).__name__}."
        ]

    if key_lower == _EXPERIENCE_PREFERENCE_KEY:
        allowed_fields = {"direction", "importance", "target"}
    elif key_lower == _REPUTATION_PREFERENCE_KEY:
        allowed_fields = {"direction", "importance"}
    else:
        return errors

    extra = set(value.keys()) - allowed_fields
    if extra:
        errors.append(
            f"Parameter '{key}' contains unregistered fields {sorted(extra)}. "
            f"Allowed fields: {sorted(allowed_fields)}."
        )

    direction = value.get("direction")
    if str(direction) not in _PROVIDER_PREFERENCE_DIRECTION:
        errors.append(
            f"Parameter '{key}.direction' must be one of "
            f"{sorted(_PROVIDER_PREFERENCE_DIRECTION)}. Received {direction!r}."
        )

    importance = value.get("importance")
    if str(importance) not in _PROVIDER_PREFERENCE_IMPORTANCE:
        errors.append(
            f"Parameter '{key}.importance' must be one of "
            f"{sorted(_PROVIDER_PREFERENCE_IMPORTANCE)}. Received {importance!r}."
        )

    if key_lower == _EXPERIENCE_PREFERENCE_KEY:
        if "target" not in value:
            errors.append(
                f"Parameter '{key}' requires 'target' (number or null)."
            )
        else:
            target = value.get("target")
            if target is not None and (
                not isinstance(target, (int, float)) or isinstance(target, bool)
            ):
                errors.append(
                    f"Parameter '{key}.target' must be a number or null. "
                    f"Received {target!r}."
                )
            elif isinstance(target, float) and not target.is_integer():
                errors.append(
                    f"Parameter '{key}.target' must be a whole number of years "
                    f"or null. Received {target!r}."
                )
            elif isinstance(target, (int, float)) and target < 0:
                errors.append(
                    f"Parameter '{key}.target' must be >= 0 or null. "
                    f"Received {target!r}."
                )

    if key_lower == _REPUTATION_PREFERENCE_KEY and "target" in value:
        errors.append(
            f"Parameter '{key}' must not include 'target'."
        )

    return errors


def _validate_customer_priorities_for_review(
    parameters: dict[str, Any], snapshot: SchemaSnapshot
) -> list[str]:
    """
    customer_priorities is a separate checkpoint from provider preferences.
    When registered, it must be addressed before ready_for_review.
    """
    definition = snapshot.get_parameter(_CUSTOMER_PRIORITIES_KEY)
    if definition is None:
        return []

    entry = _find_parameter_entry(parameters, _CUSTOMER_PRIORITIES_KEY)
    if entry is None:
        return [
            "refinement_status is ready_for_review but the customer_priorities "
            "checkpoint is unresolved. Ask once about other selection factors, "
            "or record an explicit none/decline as a collected empty object {} / "
            "not_applicable per the registry schema."
        ]

    value, status = _split_entry(entry)
    if status in {"not_collected", "needs_clarification", "unknown"}:
        return [
            "refinement_status is ready_for_review but customer_priorities "
            f"is still unresolved (status={status!r}). Complete that "
            "checkpoint separately from experience_preferences / "
            "provider_reputation_preference."
        ]

    if status == "not_applicable":
        return []

    if status != "collected":
        return [
            "refinement_status is ready_for_review but customer_priorities "
            f"has invalid status {status!r}."
        ]

    if not isinstance(value, dict):
        return [
            "refinement_status is ready_for_review but customer_priorities "
            "must be a collected object (use {} when the customer has no "
            "other priorities)."
        ]

    # Reject using this object as a stand-in for the dedicated ranking params.
    if value and _customer_priorities_only_provider_preference_standins(value):
        return [
            "customer_priorities must not store experience_preferences / "
            "provider_reputation_preference ranking values. Keep those in "
            "their own parameters; use customer_priorities for other "
            "selection factors, or {} when the customer has none."
        ]
    return []


def _customer_priorities_only_provider_preference_standins(
    value: dict[str, Any],
) -> bool:
    keys = [
        " ".join(str(key).lower().split())
        for key in value.keys()
        if str(key).strip()
    ]
    if not keys:
        return False
    return all(key in _PROVIDER_PREFERENCE_STANDIN_TERMS for key in keys)


def _find_parameter_entry(
    parameters: dict[str, Any], key: str
) -> Any | None:
    target = key.lower()
    for param_key, entry in parameters.items():
        if str(param_key).lower() == target:
            return entry
    return None


def validate_approval_payload(data: dict[str, Any]) -> None:
    errors: list[str] = []
    for index, item in enumerate(data.get("proposed_keys") or []):
        if not isinstance(item, dict):
            errors.append(f"proposed_keys[{index}] must be an object.")
            continue
        missing_fields = [
            field for field in _PROPOSED_KEY_FIELDS if field not in item
        ]
        if missing_fields:
            errors.append(
                f"proposed_keys[{index}] is missing required fields: "
                f"{missing_fields}."
            )
        if not item.get("key"):
            errors.append(f"proposed_keys[{index}] is missing a non-empty 'key'.")
        if not item.get("reason"):
            errors.append(
                f"proposed_keys[{index}] is missing a non-empty 'reason'."
            )
    for index, item in enumerate(data.get("proposed_taxonomy_entries") or []):
        if not isinstance(item, dict):
            errors.append(
                f"proposed_taxonomy_entries[{index}] must be an object."
            )
            continue
        missing_fields = [
            field for field in _PROPOSED_TAXONOMY_FIELDS if field not in item
        ]
        if missing_fields:
            errors.append(
                f"proposed_taxonomy_entries[{index}] is missing required "
                f"fields: {missing_fields}."
            )
        if not item.get("name") and not item.get("slug"):
            errors.append(
                f"proposed_taxonomy_entries[{index}] is missing a non-empty "
                "'name'."
            )
        if not item.get("reason"):
            errors.append(
                f"proposed_taxonomy_entries[{index}] is missing a non-empty "
                "'reason'."
            )
    if not isinstance(data.get("redirect_to_skill_extractor"), bool):
        errors.append("redirect_to_skill_extractor must be a boolean.")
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

    matching_roles = data.get("matching_roles")
    if not isinstance(matching_roles, dict):
        errors.append("matching_roles must be an object.")
    else:
        for key, role in matching_roles.items():
            if not isinstance(key, str) or not key.strip():
                errors.append(
                    "matching_roles keys must be non-empty parameter names."
                )
                break
            if not isinstance(role, str) or role not in _ALLOWED_MATCHING_ROLES:
                errors.append(
                    f"matching_roles['{key}'] must be one of "
                    f"{sorted(_ALLOWED_MATCHING_ROLES)}."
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

    if not isinstance(data.get("customer_priorities_asked"), bool):
        errors.append("customer_priorities_asked must be a boolean.")

    ui_actions = data.get("ui_actions")
    if not isinstance(ui_actions, dict):
        errors.append("ui_actions must be an object.")
    elif "show_location_picker" not in ui_actions:
        errors.append("ui_actions.show_location_picker is required.")
    elif not isinstance(ui_actions.get("show_location_picker"), bool):
        errors.append("ui_actions.show_location_picker must be a boolean.")

    if errors:
        raise ResponseValidationError(errors)


def _validate_matching_roles_content(
    matching_roles: Any,
    parameters: dict[str, Any],
    snapshot: SchemaSnapshot,
) -> list[str]:
    """Validate matching_roles keys, allowed values, and prompt role rules."""
    if not isinstance(matching_roles, dict):
        return ["matching_roles must be an object."]

    errors: list[str] = []
    parameter_keys_lower = {str(key).lower() for key in parameters.keys()}

    for key, role in matching_roles.items():
        key_text = str(key)
        if snapshot.get_parameter(key_text) is None:
            errors.append(
                f"matching_roles references unregistered parameter '{key_text}'."
            )
            continue
        if not isinstance(role, str) or role not in _ALLOWED_MATCHING_ROLES:
            errors.append(
                f"matching_roles['{key_text}'] must be one of "
                f"{sorted(_ALLOWED_MATCHING_ROLES)}."
            )
            continue

        key_lower = key_text.lower()
        fixed = _FIXED_MATCHING_ROLES.get(key_lower)
        if fixed and role not in fixed:
            errors.append(
                f"matching_roles['{key_text}'] must be "
                f"{sorted(fixed)[0]!r}, got {role!r}."
            )
            continue
        conditional = _CONDITIONAL_MATCHING_ROLES.get(key_lower)
        if conditional and role not in conditional:
            errors.append(
                f"matching_roles['{key_text}'] must be one of "
                f"{sorted(conditional)}, got {role!r}."
            )
            continue

        if key_lower not in parameter_keys_lower:
            errors.append(
                f"matching_roles['{key_text}'] is not present in "
                "updated_request.parameters. Include roles only for known "
                "request parameters."
            )
    return errors


def reconcile_matching_roles(
    data: dict[str, Any], snapshot: SchemaSnapshot
) -> dict[str, Any]:
    """
    Fill/correct matching_roles for known parameters using established defaults.

    Prevents ready_for_review retries when the model stores preference-like
    fields (quality_expectations, materials_provided, etc.) but forgets roles
    or assigns an invalid role for a fixed mapping.
    """
    updated = data.get("updated_request")
    if not isinstance(updated, dict):
        return data
    parameters = updated.get("parameters")
    if not isinstance(parameters, dict):
        return data

    roles = data.get("matching_roles")
    if not isinstance(roles, dict):
        roles = {}
    else:
        roles = dict(roles)

    roles_by_lower = {str(key).lower(): key for key in roles.keys()}
    for key, entry in parameters.items():
        key_text = str(key)
        if snapshot.get_parameter(key_text) is None:
            continue
        key_lower = key_text.lower()
        default_role = _default_matching_role(key_lower, entry)
        existing_key = roles_by_lower.get(key_lower)
        if existing_key is None:
            roles[key_text] = default_role
            roles_by_lower[key_lower] = key_text
            continue

        current_role = roles.get(existing_key)
        fixed = _FIXED_MATCHING_ROLES.get(key_lower)
        conditional = _CONDITIONAL_MATCHING_ROLES.get(key_lower)
        if fixed and current_role not in fixed:
            roles[existing_key] = sorted(fixed)[0]
        elif conditional and current_role not in conditional:
            roles[existing_key] = default_role
        elif current_role not in _ALLOWED_MATCHING_ROLES:
            roles[existing_key] = default_role

    data["matching_roles"] = roles
    return data


def _default_matching_role(key_lower: str, entry: Any) -> str:
    fixed = _FIXED_MATCHING_ROLES.get(key_lower)
    if fixed:
        return sorted(fixed)[0]

    value, status = _split_entry(entry)
    if key_lower == "location":
        return "not_applicable" if status == "not_applicable" else "constraint"
    if key_lower == "timing":
        timing_type = None
        if isinstance(value, dict):
            timing_type = value.get("timing_type")
        return "constraint" if timing_type == "specific" else "preference"
    if key_lower == "property_type":
        return "not_applicable" if status == "not_applicable" else "context"

    if any(
        token in key_lower
        for token in ("preference", "priority", "expectation", "budget", "warranty")
    ):
        return "preference"
    if any(
        token in key_lower
        for token in ("requirement", "constraint", "materials", "access", "certification")
    ):
        return "constraint"
    if any(
        token in key_lower
        for token in ("description", "statement", "outcome", "attempt", "reference")
    ):
        return "supporting_context"
    return "context"


def _validate_matching_roles_coverage(
    matching_roles: Any,
    parameters: dict[str, Any],
    snapshot: SchemaSnapshot,
) -> list[str]:
    """
    At ready_for_review, require a role for each known registered parameter.
    """
    if not isinstance(matching_roles, dict):
        return [
            "refinement_status is ready_for_review but matching_roles is "
            "missing or invalid."
        ]

    roles_lower = {str(key).lower(): value for key, value in matching_roles.items()}
    errors: list[str] = []
    for key in parameters.keys():
        key_text = str(key)
        if snapshot.get_parameter(key_text) is None:
            continue
        if key_text.lower() not in roles_lower:
            errors.append(
                f"refinement_status is ready_for_review but matching_roles "
                f"is missing a role for known parameter '{key_text}'."
            )
    return errors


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

    if key.lower() in _NESTED_REGISTRY_MAP_KEYS:
        if not isinstance(value, dict):
            errors.append(f"Parameter '{key}' must be an object.")
            return errors
        errors.extend(
            _validate_nested_registry_map(key, value, snapshot)
        )
        return errors

    if key.lower() == _SERVICE_DURATION_KEY:
        if not isinstance(value, dict):
            errors.append(
                "Parameter 'service_duration' must be an object matching "
                "its object_schema."
            )
            return errors
        errors.extend(_validate_object_fields(key, value, definition))
        errors.extend(_validate_service_duration_object(value, definition))
        return errors

    if key.lower() in _PROVIDER_PREFERENCE_KEYS:
        if not isinstance(value, dict):
            errors.append(
                f"Parameter '{key}' must be an object matching its object_schema."
            )
            return errors
        errors.extend(_validate_object_fields(key, value, definition))
        errors.extend(_validate_provider_preference_object(key, value))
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

    if key.lower() == "language_preference" and isinstance(value, list):
        for item in value:
            if not isinstance(item, str) or item != item.lower() or not item.strip():
                errors.append(
                    "Parameter 'language_preference' must be an array of "
                    "lowercase language name strings."
                )
                break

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


def _validate_nested_registry_map(
    key: str,
    value: dict[str, Any],
    snapshot: SchemaSnapshot,
) -> list[str]:
    """Validate customer_priorities nested registry map."""
    errors: list[str] = []

    for nested_key, nested_value in value.items():
        nested_name = str(nested_key).strip()
        if not nested_name:
            errors.append(f"Parameter '{key}' contains an empty nested key.")
            continue

        if nested_name.lower() in _PROVIDER_PREFERENCE_KEYS:
            errors.append(
                f"Parameter '{key}' must not nest '{nested_name}'. "
                "Store that value in its dedicated top-level parameter."
            )
            continue

        nested_def = snapshot.get_parameter(nested_name)
        if nested_def is None:
            errors.append(
                f"Parameter '{key}' nests unregistered key '{nested_name}'. "
                "Reuse a registered parameter or request schema approval."
            )
            continue

        nested_allowed = [
            str(item) for item in (nested_def.allowed_values or []) if item is not None
        ]
        if not nested_allowed:
            errors.append(
                f"Parameter '{key}' may only nest registered keys that have "
                f"fixed allowed_values; '{nested_name}' has none."
            )
            continue

        if str(nested_value) not in set(nested_allowed):
            errors.append(
                f"Parameter '{key}.{nested_name}' value "
                f"{nested_value!r} is not in allowed values {nested_allowed}."
            )
    return errors


def _validate_service_duration_object(
    value: dict[str, Any],
    definition: ParameterDef,
) -> list[str]:
    errors: list[str] = []
    schema = definition.object_schema or {}
    duration_type = value.get("duration_type")
    allowed = _SERVICE_DURATION_TYPES
    type_spec = schema.get("duration_type")
    if isinstance(type_spec, dict) and type_spec.get("allowed_values"):
        allowed = {str(item) for item in type_spec["allowed_values"]}

    if duration_type is None:
        errors.append(
            "Parameter 'service_duration' requires duration_type "
            f"({'/'.join(sorted(allowed))})."
        )
        return errors

    if str(duration_type) not in allowed:
        errors.append(
            f"Parameter 'service_duration.duration_type' value "
            f"{duration_type!r} is not in allowed values {sorted(allowed)}."
        )
        return errors

    if str(duration_type) != "fixed_duration":
        return errors

    for field in ("start_datetime", "end_datetime", "timezone"):
        field_value = value.get(field)
        if not isinstance(field_value, str) or not field_value.strip():
            errors.append(
                "Parameter 'service_duration' with duration_type=fixed_duration "
                f"requires non-empty '{field}'."
            )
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

"""Validate untrusted client-supplied refinement state."""

from typing import Any

from workflow.errors import ClientStateError
from workflow.location import split_parameter_entry

_SUCCESS_REQUIRED = {
    "status",
    "updated_request",
    "field_assessment",
    "next_question",
    "refinement_status",
    "ready_for_customer_review",
}
# ui_actions is required on new agent responses; older localStorage payloads
# may omit it and are normalized below.

_ALLOWED_REFINEMENT_STATUS = {"refinement_in_progress", "ready_for_review"}
_INITIAL_WORKFLOW_STAGE = "intial_refinement_request"


def initial_workflow_stage() -> str:
    return _INITIAL_WORKFLOW_STAGE


def validate_previous_response(previous: Any) -> dict[str, Any]:
    """
    Treat localStorage-supplied state as untrusted input.

    Only a complete successful Refinement Agent response is accepted.
    approval_required is an internal status and must never be replayed
    as conversation state.
    """
    if previous is None:
        raise ClientStateError("previous_response is required when provided.")
    if not isinstance(previous, dict):
        raise ClientStateError("previous_response must be a JSON object.")

    missing = _SUCCESS_REQUIRED - previous.keys()
    if missing:
        raise ClientStateError(
            "previous_response is missing required keys: "
            f"{sorted(missing)}"
        )

    if previous.get("status") != "success":
        raise ClientStateError(
            "previous_response.status must be 'success'. "
            "Internal statuses such as approval_required are not stored."
        )

    refinement_status = previous.get("refinement_status")
    if refinement_status not in _ALLOWED_REFINEMENT_STATUS:
        raise ClientStateError(
            "previous_response.refinement_status must be "
            "'refinement_in_progress' or 'ready_for_review'."
        )

    updated = previous.get("updated_request")
    if not isinstance(updated, dict):
        raise ClientStateError("previous_response.updated_request must be an object.")
    if "parameters" in updated and not isinstance(updated["parameters"], dict):
        raise ClientStateError(
            "previous_response.updated_request.parameters must be an object."
        )

    ui_actions = previous.get("ui_actions")
    if ui_actions is None:
        previous["ui_actions"] = {"show_location_picker": False}
    elif not isinstance(ui_actions, dict):
        raise ClientStateError("previous_response.ui_actions must be an object.")
    elif "show_location_picker" not in ui_actions:
        ui_actions["show_location_picker"] = bool(
            previous.get("show_location_picker", False)
        )
    elif not isinstance(ui_actions.get("show_location_picker"), bool):
        raise ClientStateError(
            "previous_response.ui_actions.show_location_picker must be a boolean."
        )

    # Older localStorage payloads may omit this flag.
    if "redirect_to_skill_extractor" not in previous:
        previous["redirect_to_skill_extractor"] = False
    elif not isinstance(previous.get("redirect_to_skill_extractor"), bool):
        raise ClientStateError(
            "previous_response.redirect_to_skill_extractor must be a boolean."
        )

    if "customer_priorities_asked" not in previous:
        # Infer for older payloads: collected/declined priorities count as asked.
        inferred = False
        updated = previous.get("updated_request")
        if isinstance(updated, dict):
            parameters = updated.get("parameters")
            if isinstance(parameters, dict):
                for key, entry in parameters.items():
                    if str(key).lower() != "customer_priorities":
                        continue
                    _value, status = split_parameter_entry(entry)
                    if status in {"collected", "not_applicable"}:
                        inferred = True
                    break
        previous["customer_priorities_asked"] = inferred
    elif not isinstance(previous.get("customer_priorities_asked"), bool):
        raise ClientStateError(
            "previous_response.customer_priorities_asked must be a boolean."
        )

    return previous


def extract_current_request(previous: dict[str, Any] | None) -> dict[str, Any]:
    """Return the full previous agent response, or {} when this is the first turn."""
    if not previous:
        return {}
    return previous


def has_collected_service_type(current_request: dict[str, Any] | None) -> bool:
    """
    True when CURRENT_REQUEST already has a collected non-empty service_type.

    Used to omit SERVICE_TAXONOMY on consecutive refinement turns.
    """
    if not isinstance(current_request, dict) or not current_request:
        return False

    updated = current_request.get("updated_request")
    if not isinstance(updated, dict):
        return False
    parameters = updated.get("parameters")
    if not isinstance(parameters, dict):
        return False

    entry = None
    for key, value in parameters.items():
        if str(key).lower() == "service_type":
            entry = value
            break
    if entry is None:
        return False

    value, status = split_parameter_entry(entry)
    if status != "collected":
        return False
    return isinstance(value, str) and bool(value.strip())


def workflow_stage_from_previous(previous: dict[str, Any] | None) -> str:
    if not previous:
        return _INITIAL_WORKFLOW_STAGE
    return "refinement_in_progress"

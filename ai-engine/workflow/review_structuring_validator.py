"""Server-side JSON and content validation for Review Structuring Agent responses."""

from __future__ import annotations

from typing import Any

from workflow.snapshot import SchemaSnapshot

_SUCCESS_REQUIRED = {
    "status",
    "review_id",
    "provider_id",
    "rating",
    "aspects",
}
_APPROVAL_REQUIRED = {"status", "proposed_aspects"}
_ERROR_REQUIRED = {"status", "errors"}
_ALLOWED_SENTIMENTS = {"positive", "negative", "mixed", "neutral"}
_ALLOWED_VALUE_TYPES = {"categorical", "boolean", "numeric"}


class ReviewStructuringValidationError(Exception):
    """One or more validation failures for a review-structuring response."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__(format_review_structuring_feedback(errors))


def format_review_structuring_feedback(errors: list[str]) -> str:
    lines = [
        "The previous response failed backend validation. "
        "Return valid JSON that follows the required output schema and "
        "uses only registered parameter keys, or request approval for "
        "genuinely missing definitions.",
        "Validation errors:",
    ]
    lines.extend(f"- {error}" for error in errors)
    return "\n".join(lines)


def validate_json_structure(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ReviewStructuringValidationError(
            ["Agent response is not a JSON object."]
        )

    status = data.get("status")
    if status == "approval_required":
        missing = _APPROVAL_REQUIRED - data.keys()
        if missing:
            raise ReviewStructuringValidationError(
                [
                    "approval_required response is missing required keys: "
                    f"{sorted(missing)}"
                ]
            )
        if not isinstance(data.get("proposed_aspects"), list):
            raise ReviewStructuringValidationError(
                ["proposed_aspects must be an array."]
            )
        return data

    if status == "error":
        missing = _ERROR_REQUIRED - data.keys()
        if missing:
            raise ReviewStructuringValidationError(
                [f"error response is missing required keys: {sorted(missing)}"]
            )
        if not isinstance(data.get("errors"), list):
            raise ReviewStructuringValidationError(["errors must be an array."])
        return data

    if status == "success":
        missing = _SUCCESS_REQUIRED - data.keys()
        if missing:
            raise ReviewStructuringValidationError(
                [f"success response is missing required keys: {sorted(missing)}"]
            )
        _validate_success_shape(data)
        return data

    raise ReviewStructuringValidationError(
        [
            f"Unknown status '{status}'. Expected 'success', "
            "'approval_required', or 'error'."
        ]
    )


def validate_success_content(
    data: dict[str, Any],
    snapshot: SchemaSnapshot,
    *,
    expected_review_id: Any = None,
    expected_provider_id: Any = None,
    expected_rating: Any = None,
) -> None:
    errors: list[str] = []

    if expected_review_id is not None and data.get("review_id") != expected_review_id:
        errors.append(
            "review_id must match the supplied input review_id unchanged."
        )
    if (
        expected_provider_id is not None
        and data.get("provider_id") != expected_provider_id
    ):
        errors.append(
            "provider_id must match the supplied input provider_id unchanged."
        )
    if expected_rating is not None and not _ratings_equal(
        data.get("rating"), expected_rating
    ):
        errors.append(
            "rating must match the supplied input rating unchanged "
            "(or null when the input rating is unavailable)."
        )

    rating = data.get("rating")
    if rating is not None:
        if not isinstance(rating, (int, float)) or isinstance(rating, bool):
            errors.append("rating must be a number from 1 to 5, or null.")
        elif rating < 1 or rating > 5:
            errors.append("rating must be between 1 and 5 inclusive, or null.")

    aspects = data.get("aspects") or []
    if not isinstance(aspects, list):
        raise ReviewStructuringValidationError(["aspects must be an array."])

    seen_keys: set[str] = set()
    for index, aspect in enumerate(aspects):
        if not isinstance(aspect, dict):
            errors.append(f"aspects[{index}] must be an object.")
            continue

        aspect_key = str(aspect.get("aspect_key") or "").strip()
        if not aspect_key:
            errors.append(f"aspects[{index}].aspect_key is required.")
            continue

        lowered = aspect_key.lower()
        if lowered in seen_keys:
            errors.append(
                f"aspects[{index}].aspect_key '{aspect_key}' is duplicated. "
                "Consolidate synonymous observations into one aspect."
            )
        seen_keys.add(lowered)

        definition = snapshot.get_parameter(aspect_key)
        if definition is None:
            errors.append(
                f"aspect_key '{aspect_key}' is not registered. "
                "Use an existing registered parameter key or return "
                "approval_required with proposed_aspects."
            )

        # aspect_value may be null, but the key must be present (table + prompt).
        if "aspect_value" not in aspect and "value" not in aspect:
            errors.append(
                f"aspects[{index}] is missing 'aspect_value' "
                "(use null when no reliable assessment exists)."
            )
        else:
            raw_value = aspect.get(
                "aspect_value", aspect.get("value")
            )
            if raw_value is not None and not isinstance(
                raw_value, (str, int, float, bool)
            ):
                errors.append(
                    f"aspects[{index}].aspect_value must be a scalar or null."
                )
            elif (
                raw_value is not None
                and definition is not None
                and isinstance(definition.allowed_values, list)
                and definition.allowed_values
            ):
                allowed = {str(v) for v in definition.allowed_values}
                if str(raw_value) not in allowed:
                    errors.append(
                        f"aspects[{index}].aspect_value '{raw_value}' is not "
                        f"in allowed values for '{aspect_key}': "
                        f"{sorted(allowed)}."
                    )

        sentiment = aspect.get("sentiment")
        if sentiment not in _ALLOWED_SENTIMENTS:
            errors.append(
                f"aspects[{index}].sentiment must be one of "
                f"{sorted(_ALLOWED_SENTIMENTS)}."
            )

        evidence = aspect.get("evidence_text")
        if not isinstance(evidence, str) or not evidence.strip():
            errors.append(
                f"aspects[{index}].evidence_text must be a non-empty string "
                "excerpt from the review."
            )

        confidence = aspect.get("confidence")
        if confidence is not None:
            if not isinstance(confidence, (int, float)) or isinstance(
                confidence, bool
            ):
                errors.append(
                    f"aspects[{index}].confidence must be a number from "
                    "0.0 to 1.0, or null."
                )
            elif confidence < 0.0 or confidence > 1.0:
                errors.append(
                    f"aspects[{index}].confidence must be between 0.0 and 1.0 "
                    "inclusive, or null."
                )

    if data.get("proposed_aspects") or data.get("proposed_parameters"):
        errors.append(
            "success responses must not include proposed_aspects. "
            "Use approval_required when new definitions are needed."
        )

    if errors:
        raise ReviewStructuringValidationError(errors)


def validate_approval_payload(data: dict[str, Any]) -> None:
    proposals = data.get("proposed_aspects") or []
    if not isinstance(proposals, list):
        raise ReviewStructuringValidationError(
            ["proposed_aspects must be an array."]
        )
    if not proposals:
        raise ReviewStructuringValidationError(
            [
                "approval_required must include at least one proposed_aspects "
                "entry."
            ]
        )

    errors: list[str] = []
    seen_keys: set[str] = set()
    for index, item in enumerate(proposals):
        if not isinstance(item, dict):
            errors.append(f"proposed_aspects[{index}] must be an object.")
            continue

        key = str(item.get("aspect_key") or "").strip()
        if not key:
            errors.append(
                f"proposed_aspects[{index}] is missing 'aspect_key'."
            )
            continue

        lowered = key.lower()
        if lowered in seen_keys:
            errors.append(
                f"proposed_aspects[{index}] duplicates aspect_key '{key}'."
            )
        seen_keys.add(lowered)

        if not str(item.get("description") or "").strip():
            errors.append(
                f"proposed_aspects[{index}] is missing 'description'."
            )

        value_type = str(item.get("value_type") or "").strip().lower()
        if value_type not in _ALLOWED_VALUE_TYPES:
            errors.append(
                f"proposed_aspects[{index}].value_type '{value_type}' is "
                f"invalid. Allowed: {sorted(_ALLOWED_VALUE_TYPES)}."
            )

        allowed_values = item.get("allowed_values")
        if not isinstance(allowed_values, list) or not allowed_values:
            errors.append(
                f"proposed_aspects[{index}].allowed_values must be a "
                "non-empty array."
            )

        value_definitions = item.get("value_definitions")
        if not isinstance(value_definitions, dict) or not value_definitions:
            errors.append(
                f"proposed_aspects[{index}].value_definitions must be a "
                "non-empty object."
            )
        elif isinstance(allowed_values, list):
            for value in allowed_values:
                if str(value) not in value_definitions:
                    errors.append(
                        f"proposed_aspects[{index}].value_definitions is "
                        f"missing a definition for allowed value '{value}'."
                    )

        related_terms = item.get("related_terms")
        if related_terms is not None and not isinstance(related_terms, list):
            errors.append(
                f"proposed_aspects[{index}].related_terms must be an "
                "array when provided."
            )

        if not str(item.get("reason") or "").strip():
            errors.append(
                f"proposed_aspects[{index}] is missing 'reason'."
            )

    if errors:
        raise ReviewStructuringValidationError(errors)


def validate_error_payload(data: dict[str, Any]) -> None:
    errors_out: list[str] = []
    for index, item in enumerate(data.get("errors") or []):
        if not isinstance(item, dict):
            errors_out.append(f"errors[{index}] must be an object.")
            continue
        if not str(item.get("code") or "").strip():
            errors_out.append(f"errors[{index}] is missing 'code'.")
        if not str(item.get("message") or "").strip():
            errors_out.append(f"errors[{index}] is missing 'message'.")
    if errors_out:
        raise ReviewStructuringValidationError(errors_out)


def proposal_fingerprint(data: dict[str, Any]) -> tuple[str, ...]:
    return tuple(
        sorted(
            str(item.get("aspect_key") or "").lower()
            for item in data.get("proposed_aspects") or []
            if isinstance(item, dict)
        )
    )


def _ratings_equal(actual: Any, expected: Any) -> bool:
    if actual is None and expected is None:
        return True
    if actual is None or expected is None:
        return False
    if isinstance(actual, bool) or isinstance(expected, bool):
        return False
    if not isinstance(actual, (int, float)) or not isinstance(expected, (int, float)):
        return False
    return float(actual) == float(expected)


def _validate_success_shape(data: dict[str, Any]) -> None:
    errors: list[str] = []
    aspects = data.get("aspects")
    if not isinstance(aspects, list):
        errors.append("aspects must be an array.")
    else:
        for index, aspect in enumerate(aspects):
            if not isinstance(aspect, dict):
                errors.append(f"aspects[{index}] must be an object.")
                continue
            for field in (
                "aspect_key",
                "aspect_value",
                "sentiment",
                "evidence_text",
                "confidence",
            ):
                # Accept legacy "value" as aspect_value.
                if field == "aspect_value":
                    if "aspect_value" not in aspect and "value" not in aspect:
                        errors.append(
                            f"aspects[{index}] is missing 'aspect_value'."
                        )
                    continue
                if field not in aspect:
                    errors.append(f"aspects[{index}] is missing '{field}'.")

    rating = data.get("rating")
    if rating is not None and (
        not isinstance(rating, (int, float)) or isinstance(rating, bool)
    ):
        errors.append("rating must be a number or null.")

    if errors:
        raise ReviewStructuringValidationError(errors)

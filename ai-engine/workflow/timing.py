"""Runtime clock input and timing-parameter validation.

Datetime values are normalized to UTC only for comparison. The IANA
timezone stored on the timing object is left unchanged.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

from workflow.errors import ClientStateError
from workflow.snapshot import ParameterDef

_ISO_DATETIME = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})$"
)
_TIMING_TYPES = {"specific", "flexible"}
_IANA_TIMEZONES: set[str] | None = None


def parse_runtime_context(raw: Any) -> tuple[str, str]:
    """
    Validate the browser clock sent with POST /request.

    Returns the current instant as a UTC ISO 8601 string and the browser
    IANA timezone. The timezone is not applied to service-location timing.
    """
    if not isinstance(raw, dict):
        raise ClientStateError(
            "runtime_context is required and must include timezone and "
            "current_datetime."
        )

    errors: list[str] = []
    timezone_name = raw.get("timezone")
    if not _is_iana_timezone(timezone_name):
        errors.append(
            "runtime_context.timezone must be a valid IANA timezone identifier."
        )

    current = raw.get("current_datetime")
    parsed = _parse_iso_datetime(current)
    if parsed is None:
        errors.append(
            "runtime_context.current_datetime must be an unambiguous "
            "ISO 8601 datetime with an explicit UTC offset."
        )

    if errors:
        raise ClientStateError(" ".join(errors))

    assert parsed is not None
    return _to_utc_iso(parsed), str(timezone_name)


def validate_timing_object(value: Any, definition: ParameterDef) -> list[str]:
    """Validate a collected timing value against its registered object_schema."""
    schema = definition.object_schema or {}
    if not schema:
        return [
            "Parameter 'timing' cannot be validated because its object_schema "
            "is missing from the registry."
        ]
    if not isinstance(value, dict):
        return ["Parameter 'timing' must be an object matching its object_schema."]

    specs = {key: _field_spec(raw) for key, raw in schema.items()}
    errors: list[str] = []

    extra = sorted(set(value.keys()) - set(specs))
    if extra:
        errors.append(
            "Parameter 'timing' contains unregistered object fields "
            f"{extra}. Allowed fields: {sorted(specs)}."
        )

    missing = sorted(set(specs) - set(value.keys()))
    if missing:
        errors.append(
            "Parameter 'timing' is missing required object fields "
            f"{missing}. Include every field defined by object_schema, "
            "using null only where that field allows it."
        )

    if "timezone" in value:
        errors.extend(_validate_timezone(value.get("timezone")))

    timing_type = value.get("timing_type")
    timing_type_ok = False
    if "timing_type" in value:
        type_errors = _validate_timing_type(timing_type, specs.get("timing_type", {}))
        errors.extend(type_errors)
        timing_type_ok = not type_errors and timing_type in _TIMING_TYPES

    instants: dict[str, datetime] = {}
    for field, spec in specs.items():
        if field not in value or field in {"timezone", "timing_type"}:
            continue
        if _is_datetime_field(field, spec):
            parsed, field_errors = _validate_datetime_field(
                field,
                value.get(field),
                spec,
            )
            errors.extend(field_errors)
            if parsed is not None:
                instants[field] = parsed
            continue
        errors.extend(_validate_generic_field(field, value.get(field), spec))

    if timing_type_ok and timing_type == "specific":
        datetime_fields = [
            field for field in _datetime_fields(specs) if field in value
        ]
        missing_boundaries = [
            field for field in datetime_fields if value.get(field) is None
        ]
        if datetime_fields and missing_boundaries:
            errors.append(
                "Parameter 'timing' uses timing_type 'specific' but "
                f"{', '.join(missing_boundaries)} "
                f"{'is' if len(missing_boundaries) == 1 else 'are'} null. "
                "A specific preference requires both start_datetime and "
                "end_datetime as non-null ISO 8601 datetimes with explicit "
                "UTC offsets. Use 'flexible' when the customer has no "
                "preferred date."
            )

    start = instants.get("start_datetime")
    end = instants.get("end_datetime")
    if start is not None and end is not None and start > end:
        errors.append(
            "Parameter 'timing' start_datetime is later than end_datetime "
            "after normalizing both values to UTC."
        )

    return errors


def _field_spec(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        lowered = raw.lower()
        spec: dict[str, Any] = {
            "type": "string",
            "nullable": bool(re.search(r"\bnull\b", lowered)),
            "description": raw,
        }
        if "iso" in lowered or "date-time" in lowered or "datetime" in lowered:
            spec["format"] = "date-time"
        if "iana" in lowered:
            spec["format"] = "iana-timezone"
        if "specific" in lowered and "flexible" in lowered:
            spec["allowed_values"] = ["specific", "flexible"]
        return spec
    return {"type": "string"}


def _is_datetime_field(field: str, spec: dict[str, Any]) -> bool:
    if spec.get("format") == "date-time":
        return True
    return field in {"start_datetime", "end_datetime"}


def _datetime_fields(specs: dict[str, dict[str, Any]]) -> list[str]:
    return [field for field, spec in specs.items() if _is_datetime_field(field, spec)]


def _validate_timing_type(value: Any, spec: dict[str, Any]) -> list[str]:
    allowed = spec.get("allowed_values") or sorted(_TIMING_TYPES)
    allowed_set = {str(item) for item in allowed}
    allowed_set &= _TIMING_TYPES
    if not allowed_set:
        allowed_set = set(_TIMING_TYPES)
    if value is None:
        # Incomplete timing is allowed while refinement is still in progress.
        # ready_for_review enforces an explicit preference separately.
        return []
    if not isinstance(value, str) or value not in allowed_set:
        choices = ", ".join(sorted(allowed_set))
        return [
            "Parameter 'timing' timing_type must be one of "
            f"{choices}. Received {value!r}."
        ]
    return []


def _validate_timezone(value: Any) -> list[str]:
    if not _is_iana_timezone(value):
        return [
            "Parameter 'timing' timezone must be a valid IANA timezone "
            f"identifier. Received {value!r}."
        ]
    return []


def _validate_datetime_field(
    field: str,
    value: Any,
    spec: dict[str, Any],
) -> tuple[datetime | None, list[str]]:
    if value is None:
        if spec.get("nullable", True):
            return None, []
        return None, [f"Parameter 'timing' {field} cannot be null."]

    parsed = _parse_iso_datetime(value)
    if parsed is None:
        return None, [
            f"Parameter 'timing' {field} must be null or an unambiguous "
            "ISO 8601 datetime with an explicit UTC offset. "
            f"Received {value!r}."
        ]

    return parsed.astimezone(timezone.utc), []


def _validate_generic_field(field: str, value: Any, spec: dict[str, Any]) -> list[str]:
    if value is None:
        if spec.get("nullable"):
            return []
        return [f"Parameter 'timing' {field} cannot be null."]

    expected = str(spec.get("type") or "string")
    if expected == "string" and not isinstance(value, str):
        return [
            f"Parameter 'timing' {field} must be a string or null, "
            f"got {type(value).__name__}."
        ]
    allowed = spec.get("allowed_values")
    if isinstance(allowed, list) and str(value) not in {str(item) for item in allowed}:
        return [
            f"Parameter 'timing' {field} value {value!r} is not one of {allowed}."
        ]
    return []


def _parse_iso_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not _ISO_DATETIME.fullmatch(value):
        return None
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed


def _to_utc_iso(value: datetime) -> str:
    utc = value.astimezone(timezone.utc)
    text = utc.strftime("%Y-%m-%dT%H:%M:%S")
    if utc.microsecond:
        fraction = f"{utc.microsecond:06d}".rstrip("0")
        text = f"{text}.{fraction}"
    return text + "Z"


def _is_iana_timezone(value: Any) -> bool:
    if not isinstance(value, str) or not value or any(char.isspace() for char in value):
        return False
    known = _iana_timezones()
    if known:
        return value in known
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        return False
    return True


def _iana_timezones() -> set[str]:
    global _IANA_TIMEZONES
    if _IANA_TIMEZONES is None:
        try:
            _IANA_TIMEZONES = set(available_timezones())
        except Exception:
            _IANA_TIMEZONES = set()
    return _IANA_TIMEZONES

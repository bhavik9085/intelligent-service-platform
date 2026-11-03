"""
Context Generator.

Reads active rows from `parameter_keys` and `service_taxonomy` in Supabase
and builds the human-readable text representations that the agents receive
as their PARAMETER_REGISTRY and SERVICE_TAXONOMY inputs.

Output format mirrors the hand-crafted example files:
  - backend/initial_parameter_keys.txt
  - backend/initial_service_taxonomy.txt

Safety rules:
- Inactive rows (is_active = False) are excluded.
- Empty tables produce a safe placeholder header, not an error.
- Invalid parent relationships (orphaned rows) are handled gracefully.
- This module never writes to the database.
"""

import json
import logging
from typing import Any

from supabase import Client

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Public identifiers — used as context_id in agent_context table
# ---------------------------------------------------------------------------

PARAMETER_KEYS_CONTEXT_ID = "initial_parameter_keys.txt"
SERVICE_TAXONOMY_CONTEXT_ID = "initial_service_taxonomy.txt"
# Separate document for skill agents — includes related_skills.
# Never send this document to the Refinement Agent.
SERVICE_TAXONOMY_WITH_SKILLS_CONTEXT_ID = "service_taxonomy_with_skills.txt"
# Provider capabilities agent — skills + related terms.
# Never send this document to the Refinement Agent.
PROVIDER_CAPABILITIES_TAXONOMY_CONTEXT_ID = "provider_capabilities_taxonomy.txt"
# Parameter key → mapped active review-aspect count.
# Used by the Context-Aware Weight Generation Agent.
REVIEW_ASPECT_COUNTS_CONTEXT_ID = "review_aspect_counts.txt"

# ---------------------------------------------------------------------------
# Parameter Registry Generator
# ---------------------------------------------------------------------------


_DATA_TYPE_SHORT = {
    "string": "str",
    "number": "num",
    "integer": "int",
    "boolean": "bool",
    "array": "arr",
    "object": "obj",
}


def generate_parameter_registry(client: Client) -> str:
    """
    Build a compact JSON map of all active parameter keys.

    Example entry:
        "experience_preferences": {
          "type":"str","req":"mandatory","vals":["low","medium","high"],
          "terms":["experience importance", ...]
        }

    Optional keys omitted when empty: vals, terms, cond, schema.
    Parameter-level descriptions are omitted to save tokens.
    Nested object-schema descriptions are stripped; types/nullability/
    allowed_values are kept.

    Returns
    -------
    str
        Compact JSON object ready for storage and agent consumption.
    """
    response = (
        client.table("parameter_keys")
        .select(
            "parameter_key, data_type, requirement_level, "
            "allowed_values, related_terms, conditions, object_schema, is_active"
        )
        .eq("is_active", True)
        .order("parameter_key")
        .execute()
    )

    rows: list[dict[str, Any]] = response.data or []

    if not rows:
        logger.warning("parameter_keys table is empty; generating empty registry.")
        return "{}\n"

    registry: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = str(row.get("parameter_key") or "").strip()
        if not key:
            continue
        registry[key] = _format_parameter_entry(row)

    # One key per line: readable diffs, near-minified token cost.
    compact_lines = ["{"]
    items = list(registry.items())
    for index, (key, value) in enumerate(items):
        entry = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        comma = "," if index < len(items) - 1 else ""
        compact_lines.append(
            f"{json.dumps(key, ensure_ascii=False)}:{entry}{comma}"
        )
    compact_lines.append("}")
    return "\n".join(compact_lines) + "\n"


def _format_parameter_entry(row: dict[str, Any]) -> dict[str, Any]:
    raw_type = str(row.get("data_type") or "").strip().lower()
    entry: dict[str, Any] = {
        "type": _DATA_TYPE_SHORT.get(raw_type, raw_type or "str"),
        "req": str(row.get("requirement_level") or "").strip() or "optional",
    }

    vals = _as_list(row.get("allowed_values"))
    if vals:
        entry["vals"] = vals

    terms = _as_list(row.get("related_terms"))
    if terms:
        entry["terms"] = terms

    cond = _as_list(row.get("conditions"))
    if cond:
        entry["cond"] = cond

    schema = _compact_object_schema(row.get("object_schema"))
    if schema:
        entry["schema"] = schema

    return entry


def _as_list(value: Any) -> list[Any]:
    """Normalize a JSONB list / JSON string / scalar into a clean list."""
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [item for item in value if item is not None and item != ""]
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return [value] if value.strip() else []
        if isinstance(parsed, list):
            return [item for item in parsed if item is not None and item != ""]
        if parsed is None or parsed == "":
            return []
        return [parsed]
    return [value]


def _compact_object_schema(schema: Any) -> dict[str, Any] | None:
    """
    Compact object schemas for token efficiency.

    Simple maps like {"age": "string | null"} are kept as-is.
    Nested field defs drop description text and keep type / nullability /
    allowed values / format only.
    """
    if not schema:
        return None
    if isinstance(schema, str):
        try:
            schema = json.loads(schema)
        except json.JSONDecodeError:
            return None
    if not isinstance(schema, dict) or not schema:
        return None

    compact: dict[str, Any] = {}
    for field, spec in schema.items():
        if isinstance(spec, dict):
            field_def: dict[str, Any] = {}
            raw_type = spec.get("type")
            if raw_type is not None:
                type_text = str(raw_type).strip().lower()
                field_def["type"] = _DATA_TYPE_SHORT.get(type_text, type_text)
            if spec.get("nullable") is True or (
                isinstance(raw_type, str) and "| null" in raw_type
            ):
                field_def["null"] = True
            if "allowed_values" in spec and spec["allowed_values"] is not None:
                field_def["vals"] = _as_list(spec["allowed_values"])
            elif "enum" in spec and spec["enum"] is not None:
                field_def["vals"] = _as_list(spec["enum"])
            fmt = spec.get("format")
            if fmt:
                field_def["fmt"] = fmt
            # Fallback: keep a short type string if nothing else useful.
            if not field_def and "type" in spec:
                field_def["type"] = str(spec["type"])
            compact[str(field)] = field_def or spec
        else:
            # e.g. "age": "string | null"
            text = str(spec)
            lowered = text.lower().replace(" ", "")
            for full, short in _DATA_TYPE_SHORT.items():
                if lowered.startswith(full):
                    field_def = {"type": short}
                    if "null" in lowered:
                        field_def["null"] = True
                    compact[str(field)] = field_def
                    break
            else:
                compact[str(field)] = text
    return compact or None


def _flatten_json_list(value: Any) -> str:
    """Convert a JSONB list (or None) to a comma-separated string."""
    items = _as_list(value)
    return ", ".join(str(v) for v in items)


def _format_object_schema(schema: Any) -> str:
    """Pretty-print an object schema dict or JSON string (legacy helper)."""
    compact = _compact_object_schema(schema)
    if compact is not None:
        return json.dumps(compact, ensure_ascii=False, separators=(",", ":"))
    return str(schema)


# ---------------------------------------------------------------------------
# Service Taxonomy Generator
# ---------------------------------------------------------------------------


def generate_service_taxonomy(client: Client) -> str:
    """
    Build a hierarchical text representation of the active service taxonomy.

    Format:
        {category-slug}
          > {subcategory-slug}
            >> {service-type-slug}
                  Description: ...
                  Related Terms: ...

    Returns
    -------
    str
        Full text content ready for storage and agent consumption.
    """
    response = (
        client.table("service_taxonomy")
        .select(
            "id, parent_id, name, slug, description, entry_type, "
            "related_terms, is_active"
        )
        .eq("is_active", True)
        .execute()
    )

    rows: list[dict[str, Any]] = response.data or []

    if not rows:
        logger.warning("service_taxonomy table is empty; generating empty taxonomy.")
        return "SERVICE TAXONOMY\n\n(No active taxonomy entries registered.)\n"

    # Build lookup maps.
    by_id: dict[str, dict] = {r["id"]: r for r in rows}

    categories: list[dict] = [
        r for r in rows if r["entry_type"] == "category"
    ]
    subcategories: list[dict] = [
        r for r in rows if r["entry_type"] == "subcategory"
    ]
    service_types: list[dict] = [
        r for r in rows if r["entry_type"] == "service_type"
    ]

    # Map parent_id → children.
    sub_by_parent: dict[str, list[dict]] = {}
    for sub in subcategories:
        pid = sub.get("parent_id")
        if pid:
            sub_by_parent.setdefault(pid, []).append(sub)

    svc_by_parent: dict[str, list[dict]] = {}
    for svc in service_types:
        pid = svc.get("parent_id")
        if pid:
            svc_by_parent.setdefault(pid, []).append(svc)

    output_lines: list[str] = []

    for cat in sorted(categories, key=lambda r: r.get("slug", "")):
        output_lines.append(cat["slug"])

        for sub in sorted(
            sub_by_parent.get(cat["id"], []),
            key=lambda r: r.get("slug", ""),
        ):
            output_lines.append(f"  > {sub['slug']}")

            for svc in sorted(
                svc_by_parent.get(sub["id"], []),
                key=lambda r: r.get("slug", ""),
            ):
                output_lines.append(f"    >> {svc['slug']}")

                desc = svc.get("description") or ""
                if desc:
                    output_lines.append(f"          Description: {desc}")

                related = _flatten_json_list(svc.get("related_terms"))
                if related:
                    output_lines.append(f"          Related Terms: {related}")

        output_lines.append("")  # blank line between top-level categories

    return "\n".join(output_lines)


# ---------------------------------------------------------------------------
# Service Taxonomy + Skills Generator (skill agents only)
# ---------------------------------------------------------------------------


def generate_service_taxonomy_with_skills(client: Client) -> str:
    """
    Build taxonomy text for Skill Extraction / Skill Approval agents.

    Includes category, subcategory, service type (skill leaf), description,
    and related_skills. Does not include related_terms.

    This document must never be sent to the Refinement Agent.
    """
    response = (
        client.table("service_taxonomy")
        .select(
            "id, parent_id, name, slug, description, entry_type, "
            "related_skills, is_active"
        )
        .eq("is_active", True)
        .execute()
    )

    rows: list[dict[str, Any]] = response.data or []

    if not rows:
        logger.warning(
            "service_taxonomy table is empty; generating empty skills taxonomy."
        )
        return (
            "SERVICE TAXONOMY (WITH RELATED SKILLS)\n\n"
            "(No active taxonomy entries registered.)\n"
        )

    categories: list[dict] = [
        r for r in rows if r["entry_type"] == "category"
    ]
    subcategories: list[dict] = [
        r for r in rows if r["entry_type"] == "subcategory"
    ]
    service_types: list[dict] = [
        r for r in rows if r["entry_type"] == "service_type"
    ]

    sub_by_parent: dict[str, list[dict]] = {}
    for sub in subcategories:
        pid = sub.get("parent_id")
        if pid:
            sub_by_parent.setdefault(pid, []).append(sub)

    svc_by_parent: dict[str, list[dict]] = {}
    for svc in service_types:
        pid = svc.get("parent_id")
        if pid:
            svc_by_parent.setdefault(pid, []).append(svc)

    output_lines: list[str] = [
        "SERVICE TAXONOMY (WITH RELATED SKILLS)",
        "category",
        "  > subcategory",
        "    >> service_type",
        "          Description: ...",
        "          Related Skills: skill_a, skill_b",
        "",
    ]

    for cat in sorted(categories, key=lambda r: r.get("slug", "")):
        output_lines.append(cat["slug"])

        for sub in sorted(
            sub_by_parent.get(cat["id"], []),
            key=lambda r: r.get("slug", ""),
        ):
            output_lines.append(f"  > {sub['slug']}")

            for svc in sorted(
                svc_by_parent.get(sub["id"], []),
                key=lambda r: r.get("slug", ""),
            ):
                output_lines.append(f"    >> {svc['slug']}")

                desc = svc.get("description") or ""
                if desc:
                    output_lines.append(f"          Description: {desc}")

                skills = _flatten_json_list(svc.get("related_skills"))
                if skills:
                    output_lines.append(f"          Related Skills: {skills}")
                else:
                    output_lines.append("          Related Skills: (none)")

        output_lines.append("")

    return "\n".join(output_lines)


# ---------------------------------------------------------------------------
# Provider Capabilities Taxonomy (skills + related terms)
# ---------------------------------------------------------------------------


def generate_provider_capabilities_taxonomy(client: Client) -> str:
    """
    Build taxonomy text for the Provider Capabilities Extraction Agent.

    Includes category, subcategory, service type slug, description,
    related_skills, and related_terms.
    """
    response = (
        client.table("service_taxonomy")
        .select(
            "id, parent_id, name, slug, description, entry_type, "
            "related_terms, related_skills, is_active"
        )
        .eq("is_active", True)
        .execute()
    )

    rows: list[dict[str, Any]] = response.data or []

    if not rows:
        logger.warning(
            "service_taxonomy table is empty; generating empty provider taxonomy."
        )
        return (
            "SERVICE TAXONOMY (PROVIDER CAPABILITIES)\n\n"
            "(No active taxonomy entries registered.)\n"
        )

    categories: list[dict] = [
        r for r in rows if r["entry_type"] == "category"
    ]
    subcategories: list[dict] = [
        r for r in rows if r["entry_type"] == "subcategory"
    ]
    service_types: list[dict] = [
        r for r in rows if r["entry_type"] == "service_type"
    ]

    sub_by_parent: dict[str, list[dict]] = {}
    for sub in subcategories:
        pid = sub.get("parent_id")
        if pid:
            sub_by_parent.setdefault(pid, []).append(sub)

    svc_by_parent: dict[str, list[dict]] = {}
    for svc in service_types:
        pid = svc.get("parent_id")
        if pid:
            svc_by_parent.setdefault(pid, []).append(svc)

    output_lines: list[str] = [
        "SERVICE TAXONOMY (PROVIDER CAPABILITIES)",
        "category",
        "  > subcategory",
        "    >> service_type",
        "          Description: ...",
        "          Related Skills: skill_a, skill_b",
        "          Related Terms: term_a, term_b",
        "",
    ]

    for cat in sorted(categories, key=lambda r: r.get("slug", "")):
        output_lines.append(cat["slug"])

        for sub in sorted(
            sub_by_parent.get(cat["id"], []),
            key=lambda r: r.get("slug", ""),
        ):
            output_lines.append(f"  > {sub['slug']}")

            for svc in sorted(
                svc_by_parent.get(sub["id"], []),
                key=lambda r: r.get("slug", ""),
            ):
                output_lines.append(f"    >> {svc['slug']}")

                desc = svc.get("description") or ""
                if desc:
                    output_lines.append(f"          Description: {desc}")

                skills = _flatten_json_list(svc.get("related_skills"))
                output_lines.append(
                    f"          Related Skills: {skills if skills else '(none)'}"
                )

                related = _flatten_json_list(svc.get("related_terms"))
                if related:
                    output_lines.append(f"          Related Terms: {related}")

        output_lines.append("")

    return "\n".join(output_lines)


# ---------------------------------------------------------------------------
# Review Aspect Counts (parameter_key → mapped aspect count)
# ---------------------------------------------------------------------------


def generate_review_aspect_counts(client: Client) -> str:
    """
    Build a compact text map of active parameter keys to mapped aspect counts.

    Source tables:
      - parameter_keys (active rows)
      - parameter_review_aspect_mapping (aspect_key → parameter_key)

    Only mappings whose aspect_key is itself an active parameter_keys row
    are counted. Format (one entry per line):

        quality_expectations:6
        provider_reputation_preference:3

    Returns
    -------
    str
        Full text content ready for storage and agent consumption.
    """
    param_response = (
        client.table("parameter_keys")
        .select("parameter_key, is_active")
        .eq("is_active", True)
        .order("parameter_key")
        .execute()
    )
    param_rows: list[dict[str, Any]] = param_response.data or []
    active_keys = [
        str(row.get("parameter_key") or "").strip()
        for row in param_rows
        if str(row.get("parameter_key") or "").strip()
    ]
    active_set = set(active_keys)

    if not active_keys:
        logger.warning(
            "parameter_keys table is empty; generating empty review aspect counts."
        )
        return ""

    counts: dict[str, int] = {key: 0 for key in active_keys}

    try:
        mapping_response = (
            client.table("parameter_review_aspect_mapping")
            .select("aspect_key, parameter_key")
            .execute()
        )
    except Exception as exc:
        logger.error(
            "Failed to load parameter_review_aspect_mapping: %s", exc
        )
        raise

    for row in mapping_response.data or []:
        aspect_key = str(row.get("aspect_key") or "").strip()
        parameter_key = str(row.get("parameter_key") or "").strip()
        if not aspect_key or not parameter_key:
            continue
        # Count only when both ends reference known active keys.
        if aspect_key not in active_set:
            continue
        if parameter_key not in counts:
            # Prefer exact match; fall back to case-insensitive.
            lowered = parameter_key.lower()
            matched = next(
                (k for k in counts if k.lower() == lowered), None
            )
            if matched is None:
                continue
            parameter_key = matched
        counts[parameter_key] += 1

    lines = [f"{key}:{counts[key]}" for key in active_keys]
    return "\n".join(lines) + ("\n" if lines else "")

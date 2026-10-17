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

# ---------------------------------------------------------------------------
# Parameter Registry Generator
# ---------------------------------------------------------------------------


def generate_parameter_registry(client: Client) -> str:
    """
    Build a text representation of all active parameter keys.

    Format (per entry):
        {parameter_key} | {data_type} | {requirement_level}
        Description: {description}
        Related terms: {related_terms}
        Conditions: {conditions}
        Allowed Values: {allowed_values}
        Object Schema: {object_schema}     (only when present)

    Returns
    -------
    str
        Full text content ready for storage and agent consumption.
    """
    response = (
        client.table("parameter_keys")
        .select(
            "parameter_key, description, data_type, requirement_level, "
            "allowed_values, related_terms, conditions, object_schema, is_active"
        )
        .eq("is_active", True)
        .order("parameter_key")
        .execute()
    )

    rows: list[dict[str, Any]] = response.data or []

    header_lines = [
        "PARAMETER REGISTRY",
        "parameter_key | data_type | requirement_level",
        "Description: description",
        "Related terms: related_terms (each item, separated by a comma)",
        "Conditions: conditions (each item, separated by a comma)",
        "Allowed Values: allowed_values (each item, separated by a comma)",
    ]

    if not rows:
        logger.warning("parameter_keys table is empty; generating empty registry.")
        return "\n".join(header_lines) + "\n\n(No active parameter keys registered.)\n"

    entry_blocks: list[str] = []
    for row in rows:
        block = _format_parameter_entry(row)
        entry_blocks.append(block)

    return "\n".join(header_lines) + "\n\n" + "\n\n".join(entry_blocks) + "\n"


def _format_parameter_entry(row: dict[str, Any]) -> str:
    key = row.get("parameter_key", "")
    dtype = row.get("data_type", "")
    level = row.get("requirement_level", "")

    lines: list[str] = [f"{key} | {dtype} | {level}"]

    description = row.get("description") or ""
    if description:
        lines.append(f"Description: {description}")

    related_terms = _flatten_json_list(row.get("related_terms"))
    if related_terms:
        lines.append(f"Related terms: {related_terms}")

    conditions = _flatten_json_list(row.get("conditions"))
    if conditions:
        lines.append(f"Conditions: {conditions}")

    allowed_values = _flatten_json_list(row.get("allowed_values"))
    if allowed_values:
        lines.append(f"Allowed Values: {allowed_values}")

    object_schema = row.get("object_schema")
    if object_schema:
        schema_str = _format_object_schema(object_schema)
        lines.append(f"Object Schema: {schema_str}")

    return "\n".join(lines)


def _flatten_json_list(value: Any) -> str:
    """Convert a JSONB list (or None) to a comma-separated string."""
    if not value:
        return ""
    if isinstance(value, list):
        return ", ".join(str(v) for v in value if v is not None)
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return ", ".join(str(v) for v in parsed if v is not None)
        except json.JSONDecodeError:
            return value
    return str(value)


def _format_object_schema(schema: Any) -> str:
    """Pretty-print an object schema dict or JSON string."""
    if isinstance(schema, dict):
        if any(isinstance(value, (dict, list)) for value in schema.values()):
            return json.dumps(schema, ensure_ascii=False, indent=2)
        inner = "\n".join(
            f'  "{k}": "{v}"' for k, v in schema.items()
        )
        return "{\n" + inner + "\n}"
    if isinstance(schema, str):
        try:
            parsed = json.loads(schema)
            if isinstance(parsed, dict):
                return _format_object_schema(parsed)
        except json.JSONDecodeError:
            pass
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

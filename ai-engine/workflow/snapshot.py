"""Load structured registry and taxonomy snapshots from Supabase."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any

from supabase import Client

logger = logging.getLogger(__name__)

DATA_TYPES = {"string", "number", "integer", "boolean", "array", "object"}
REQUIREMENT_LEVELS = {"mandatory", "conditional", "optional"}
ENTRY_TYPES = {"category", "subcategory", "service_type"}
PARAMETER_STATUSES = {
    "collected",
    "not_collected",
    "unknown",
    "not_applicable",
    "needs_clarification",
}


@dataclass
class ParameterDef:
    parameter_key: str
    description: str | None
    data_type: str
    requirement_level: str
    allowed_values: list[Any] | None
    related_terms: list[Any] | None
    conditions: list[Any] | None
    object_schema: dict[str, Any] | None
    is_active: bool = True


@dataclass
class TaxonomyNode:
    id: str
    parent_id: str | None
    name: str
    slug: str
    description: str | None
    entry_type: str
    related_terms: list[Any] | None
    related_skills: list[Any] | None = None
    is_active: bool = True

    def related_skills_list(self) -> list[str]:
        skills = as_list(self.related_skills) or []
        return [str(item) for item in skills if item is not None and str(item).strip()]


@dataclass
class SchemaSnapshot:
    parameters: dict[str, ParameterDef] = field(default_factory=dict)
    taxonomy_by_id: dict[str, TaxonomyNode] = field(default_factory=dict)
    taxonomy_by_slug: dict[str, TaxonomyNode] = field(default_factory=dict)
    taxonomy_by_name: dict[str, TaxonomyNode] = field(default_factory=dict)

    def get_parameter(self, key: str) -> ParameterDef | None:
        if key in self.parameters:
            return self.parameters[key]
        lowered = key.lower()
        for existing, definition in self.parameters.items():
            if existing.lower() == lowered:
                return definition
        return None

    def get_taxonomy(
        self, *, slug: str | None = None, name: str | None = None
    ) -> TaxonomyNode | None:
        if slug:
            node = self.taxonomy_by_slug.get(slug) or self.taxonomy_by_slug.get(
                slug.lower()
            )
            if node:
                return node
            for existing, candidate in self.taxonomy_by_slug.items():
                if existing.lower() == slug.lower():
                    return candidate
        if name:
            node = self.taxonomy_by_name.get(name.lower())
            if node:
                return node
            slugified = slugify(name)
            return self.get_taxonomy(slug=slugified)
        return None

    def service_types(self) -> list[TaxonomyNode]:
        return [
            n
            for n in self.taxonomy_by_id.values()
            if n.entry_type == "service_type" and n.is_active
        ]

    def get_related_skills(self, service_type: str) -> list[str]:
        node = self.get_taxonomy(slug=service_type, name=service_type)
        if node is None or node.entry_type != "service_type":
            return []
        return node.related_skills_list()

    def find_related_skill(
        self, service_type: str, skill: str
    ) -> str | None:
        """Return the exact registered skill name if present for the service."""
        target = normalize_skill_name(skill)
        if not target:
            return None
        for existing in self.get_related_skills(service_type):
            if normalize_skill_name(existing) == target:
                return existing
        return None

    def find_global_skill(self, skill: str) -> str | None:
        """Return the first exact registered skill name found across all services."""
        target = normalize_skill_name(skill)
        if not target:
            return None
        for node in self.service_types():
            for existing in node.related_skills_list():
                if normalize_skill_name(existing) == target:
                    return existing
        return None


def slugify(value: str) -> str:
    import re

    text = (value or "").strip().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


def normalize_skill_name(value: str) -> str:
    """Normalize a skill identifier to lowercase snake_case."""
    import re

    text = (value or "").strip().lower()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    return text.strip("_")


def as_list(value: Any) -> list[Any] | None:
    if value is None or value == "":
        return None
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped or stripped.lower() in {"null", "none"}:
            return None
        try:
            parsed = json.loads(stripped)
            if isinstance(parsed, list):
                return parsed
        except json.JSONDecodeError:
            pass
        if "," in stripped:
            return [part.strip() for part in stripped.split(",") if part.strip()]
        return [stripped]
    return [value]


def as_object_schema(value: Any) -> dict[str, Any] | None:
    if not value:
        return None
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            return None
    return None


def load_snapshot(client: Client) -> SchemaSnapshot:
    snapshot = SchemaSnapshot()

    try:
        param_resp = (
            client.table("parameter_keys")
            .select(
                "parameter_key, description, data_type, requirement_level, "
                "allowed_values, related_terms, conditions, object_schema, is_active"
            )
            .eq("is_active", True)
            .execute()
        )
    except Exception:
        logger.warning(
            "parameter_keys.object_schema is unavailable; loading without it."
        )
        param_resp = (
            client.table("parameter_keys")
            .select(
                "parameter_key, description, data_type, requirement_level, "
                "allowed_values, related_terms, conditions, is_active"
            )
            .eq("is_active", True)
            .execute()
        )
    for row in param_resp.data or []:
        key = row.get("parameter_key")
        if not key:
            continue
        definition = ParameterDef(
            parameter_key=key,
            description=row.get("description"),
            data_type=str(row.get("data_type") or ""),
            requirement_level=str(row.get("requirement_level") or ""),
            allowed_values=as_list(row.get("allowed_values")),
            related_terms=as_list(row.get("related_terms")),
            conditions=as_list(row.get("conditions")),
            object_schema=as_object_schema(row.get("object_schema")),
            is_active=bool(row.get("is_active", True)),
        )
        snapshot.parameters[key] = definition

    try:
        tax_resp = (
            client.table("service_taxonomy")
            .select(
                "id, parent_id, name, slug, description, entry_type, "
                "related_terms, related_skills, is_active"
            )
            .eq("is_active", True)
            .execute()
        )
    except Exception:
        logger.warning(
            "service_taxonomy.related_skills is unavailable; loading without it."
        )
        tax_resp = (
            client.table("service_taxonomy")
            .select(
                "id, parent_id, name, slug, description, entry_type, "
                "related_terms, is_active"
            )
            .eq("is_active", True)
            .execute()
        )
    for row in tax_resp.data or []:
        node_id = str(row.get("id"))
        node = TaxonomyNode(
            id=node_id,
            parent_id=str(row["parent_id"]) if row.get("parent_id") else None,
            name=row.get("name") or "",
            slug=row.get("slug") or "",
            description=row.get("description"),
            entry_type=str(row.get("entry_type") or ""),
            related_terms=as_list(row.get("related_terms")),
            related_skills=as_list(row.get("related_skills")),
            is_active=bool(row.get("is_active", True)),
        )
        snapshot.taxonomy_by_id[node_id] = node
        if node.slug:
            snapshot.taxonomy_by_slug[node.slug] = node
            snapshot.taxonomy_by_slug[node.slug.lower()] = node
        if node.name:
            snapshot.taxonomy_by_name[node.name.lower()] = node

    logger.debug(
        "Loaded schema snapshot: %d parameters, %d taxonomy entries.",
        len(snapshot.parameters),
        len(snapshot.taxonomy_by_id),
    )
    return snapshot

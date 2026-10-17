"""Exact-match checks, Schema Review processing, and schema registration."""

from __future__ import annotations

import logging
from typing import Any, Callable

from supabase import Client

from workflow.errors import SchemaRegistrationError
from workflow.limits import MAX_REVIEW_ATTEMPTS
from workflow.snapshot import (
    DATA_TYPES,
    ENTRY_TYPES,
    REQUIREMENT_LEVELS,
    SchemaSnapshot,
    TaxonomyNode,
    as_list,
    as_object_schema,
    load_snapshot,
    slugify,
)

logger = logging.getLogger(__name__)

ReviewFn = Callable[[dict[str, Any]], dict[str, Any]]


def process_approval_required(
    *,
    client: Client,
    snapshot: SchemaSnapshot,
    approval_response: dict[str, Any],
    parameter_registry: str,
    service_taxonomy: str,
    run_review: ReviewFn,
) -> tuple[list[dict[str, Any]], bool]:
    """
    Resolve approval_required proposals.

    Returns
    -------
    mappings : list[dict]
        Backend-validated mappings for the next Refinement Agent call.
    schema_changed : bool
        True when new registry/taxonomy rows were inserted.
    """
    proposed_keys = [
        item
        for item in (approval_response.get("proposed_keys") or [])
        if isinstance(item, dict)
    ]
    proposed_taxonomy = [
        item
        for item in (approval_response.get("proposed_taxonomy_entries") or [])
        if isinstance(item, dict)
    ]

    mappings: list[dict[str, Any]] = []
    unresolved_keys: list[dict[str, Any]] = []
    unresolved_taxonomy: list[dict[str, Any]] = []

    for proposal in proposed_keys:
        existing = snapshot.get_parameter(str(proposal.get("key") or ""))
        if existing:
            mappings.append(
                {
                    "proposed_key": proposal.get("key"),
                    "action": "replace",
                    "maps_to": existing.parameter_key,
                    "maps_to_existing": True,
                    "reason": "Exact match found in parameter_keys.",
                }
            )
        else:
            unresolved_keys.append(proposal)

    for proposal in proposed_taxonomy:
        existing = _existing_taxonomy_for_proposal(snapshot, proposal)
        if existing:
            mappings.append(
                {
                    "proposed_entry": proposal.get("name") or proposal.get("slug"),
                    "action": "replace",
                    "maps_to": existing.slug,
                    "maps_to_existing": True,
                    "reason": "Exact match found in service_taxonomy.",
                }
            )
        else:
            unresolved_taxonomy.append(proposal)

    schema_changed = False
    if not unresolved_keys and not unresolved_taxonomy:
        return mappings, schema_changed

    review = _run_review_with_retries(
        run_review,
        {
            "parameter_registry": parameter_registry,
            "service_taxonomy": service_taxonomy,
            "proposed_keys": unresolved_keys,
            "proposed_taxonomy_entries": unresolved_taxonomy,
        },
    )

    key_mappings, keys_changed = _process_key_reviews(
        client, snapshot, review.get("key_reviews") or [], unresolved_keys
    )
    tax_mappings, tax_changed = _process_taxonomy_reviews(
        client, snapshot, review.get("taxonomy_reviews") or [], unresolved_taxonomy
    )
    mappings.extend(key_mappings)
    mappings.extend(tax_mappings)
    return mappings, keys_changed or tax_changed


def refresh_snapshot(client: Client) -> SchemaSnapshot:
    return load_snapshot(client)


def _run_review_with_retries(
    run_review: ReviewFn, payload: dict[str, Any]
) -> dict[str, Any]:
    from workflow.errors import ValidationRetryExhausted

    last_error = "Schema Review Agent returned an invalid response."
    attempt_payload = dict(payload)
    for attempt in range(1, MAX_REVIEW_ATTEMPTS + 1):
        try:
            result = run_review(attempt_payload)
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            attempt_payload["validation_feedback"] = (
                "The previous Schema Review call failed. "
                f"Return valid JSON with status=review_completed. Error: {exc}"
            )
            logger.warning(
                "Schema Review attempt %d/%d failed: %s",
                attempt,
                MAX_REVIEW_ATTEMPTS,
                exc,
            )
            continue

        errors = _validate_review_shape(result)
        if not errors:
            return result
        last_error = "; ".join(errors)
        attempt_payload["validation_feedback"] = (
            "The previous Schema Review response failed validation:\n"
            + "\n".join(f"- {e}" for e in errors)
        )

    raise ValidationRetryExhausted(
        f"Schema Review Agent did not return a valid response: {last_error}"
    )


def _validate_review_shape(result: Any) -> list[str]:
    if not isinstance(result, dict):
        return ["Review response is not a JSON object."]
    errors: list[str] = []
    if result.get("status") != "review_completed":
        errors.append(
            f"Unexpected review status '{result.get('status')}'; "
            "expected 'review_completed'."
        )
    if not isinstance(result.get("key_reviews"), list):
        errors.append("key_reviews must be an array.")
    if not isinstance(result.get("taxonomy_reviews"), list):
        errors.append("taxonomy_reviews must be an array.")
    return errors


def _existing_taxonomy_for_proposal(
    snapshot: SchemaSnapshot, proposal: dict[str, Any]
) -> TaxonomyNode | None:
    name = str(proposal.get("name") or "")
    slug = str(proposal.get("slug") or "") or slugify(name)
    return snapshot.get_taxonomy(slug=slug, name=name)


def _process_key_reviews(
    client: Client,
    snapshot: SchemaSnapshot,
    reviews: list[Any],
    original_proposals: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], bool]:
    mappings: list[dict[str, Any]] = []
    changed = False
    proposals_by_key = {
        str(item.get("key") or "").lower(): item for item in original_proposals
    }

    for review in reviews:
        if not isinstance(review, dict):
            continue
        decision = str(review.get("decision") or "").lower()
        proposed_key = str(review.get("proposed_key") or "")
        original = proposals_by_key.get(proposed_key.lower(), {})

        if decision == "approve":
            definition = review.get("approved_key") or _proposal_as_definition(
                original
            )
            inserted, registered_key = _register_parameter(
                client, snapshot, definition
            )
            changed = changed or inserted
            mappings.append(
                {
                    "proposed_key": proposed_key or original.get("key"),
                    "action": "approve",
                    "maps_to": registered_key,
                    "newly_registered": inserted,
                    "reason": review.get("reason"),
                }
            )
        elif decision == "replace":
            try:
                target = _resolve_key_mapping(snapshot, review)
            except SchemaRegistrationError as exc:
                mappings.append(
                    {
                        "proposed_key": proposed_key or original.get("key"),
                        "action": "reject",
                        "maps_to": None,
                        "reason": str(exc),
                    }
                )
                continue
            mappings.append(
                {
                    "proposed_key": proposed_key or original.get("key"),
                    "action": "replace",
                    "maps_to": target,
                    "maps_to_existing": True,
                    "reason": review.get("reason"),
                }
            )
        elif decision == "reject":
            mappings.append(
                {
                    "proposed_key": proposed_key or original.get("key"),
                    "action": "reject",
                    "maps_to": None,
                    "reason": review.get("reason")
                    or "Proposal was rejected and must not be used.",
                }
            )
        elif decision == "needs_clarification":
            mappings.append(
                {
                    "proposed_key": proposed_key or original.get("key"),
                    "action": "needs_clarification",
                    "maps_to": None,
                    "reason": review.get("reason")
                    or "Proposal requires clarification; do not register it.",
                }
            )
        else:
            mappings.append(
                {
                    "proposed_key": proposed_key,
                    "action": "reject",
                    "maps_to": None,
                    "reason": f"Unknown review decision '{decision}'.",
                }
            )
    return mappings, changed


def _proposal_as_definition(proposal: dict[str, Any]) -> dict[str, Any]:
    return {
        "parameter_key": proposal.get("key"),
        "description": proposal.get("description"),
        "data_type": proposal.get("data_type"),
        "requirement_level": proposal.get("requirement_level") or "optional",
        "allowed_values": proposal.get("allowed_values"),
        "related_terms": proposal.get("related_terms"),
        "conditions": proposal.get("conditions"),
        "object_schema": proposal.get("object_schema"),
    }


def _resolve_key_mapping(snapshot: SchemaSnapshot, review: dict[str, Any]) -> str:
    approved = review.get("approved_key") or {}
    maps_to = (
        approved.get("parameter_key")
        or review.get("maps_to")
        or review.get("existing_key")
    )
    if not maps_to:
        raise SchemaRegistrationError(
            "Schema Review replace decision did not identify a target parameter."
        )
    target = str(maps_to)
    root, field = _split_object_path(target)
    definition = snapshot.get_parameter(root)
    if definition is None:
        raise SchemaRegistrationError(
            f"Recommended mapping target '{target}' does not exist in the "
            "parameter registry."
        )
    if field:
        schema = definition.object_schema or {}
        if field not in schema:
            raise SchemaRegistrationError(
                f"Recommended object field '{field}' is not defined in "
                f"object_schema for '{root}'."
            )
        return f"{definition.parameter_key}.{field}"
    return definition.parameter_key


def _split_object_path(target: str) -> tuple[str, str | None]:
    if "." not in target:
        return target, None
    root, field = target.split(".", 1)
    return root, field


def _register_parameter(
    client: Client, snapshot: SchemaSnapshot, definition: dict[str, Any]
) -> tuple[bool, str]:
    key = str(definition.get("parameter_key") or "").strip()
    if not key:
        raise SchemaRegistrationError("Cannot register a parameter without a key.")

    existing = snapshot.get_parameter(key)
    if existing:
        return False, existing.parameter_key

    data_type = str(definition.get("data_type") or "string").lower()
    if data_type not in DATA_TYPES:
        raise SchemaRegistrationError(
            f"Cannot register '{key}': invalid data_type '{data_type}'."
        )
    requirement = str(definition.get("requirement_level") or "optional").lower()
    if requirement not in REQUIREMENT_LEVELS:
        raise SchemaRegistrationError(
            f"Cannot register '{key}': invalid requirement_level '{requirement}'."
        )

    row: dict[str, Any] = {
        "parameter_key": key,
        "description": definition.get("description"),
        "data_type": data_type,
        "requirement_level": requirement,
        "allowed_values": as_list(definition.get("allowed_values")),
        "related_terms": as_list(definition.get("related_terms")),
        "conditions": as_list(definition.get("conditions")),
        "is_active": True,
    }
    object_schema = as_object_schema(definition.get("object_schema"))
    if object_schema:
        row["object_schema"] = object_schema

    inserted = _insert_parameter_row(client, row)
    from workflow.snapshot import ParameterDef

    snapshot.parameters[key] = ParameterDef(
        parameter_key=key,
        description=row.get("description"),
        data_type=data_type,
        requirement_level=requirement,
        allowed_values=row.get("allowed_values"),
        related_terms=row.get("related_terms"),
        conditions=row.get("conditions"),
        object_schema=object_schema,
    )
    return inserted, key


def _insert_parameter_row(client: Client, row: dict[str, Any]) -> bool:
    try:
        response = client.table("parameter_keys").insert(row).execute()
        return bool(response.data)
    except Exception as exc:  # noqa: BLE001
        message = str(exc).lower()
        if "object_schema" in message:
            row = {k: v for k, v in row.items() if k != "object_schema"}
            try:
                response = client.table("parameter_keys").insert(row).execute()
                return bool(response.data)
            except Exception as inner:  # noqa: BLE001
                return _reuse_parameter_on_conflict(client, row["parameter_key"], inner)
        return _reuse_parameter_on_conflict(client, row["parameter_key"], exc)


def _reuse_parameter_on_conflict(client: Client, key: str, exc: Exception) -> bool:
    existing = (
        client.table("parameter_keys")
        .select("parameter_key")
        .eq("parameter_key", key)
        .limit(1)
        .execute()
    )
    if existing.data:
        logger.info("Reusing existing parameter_key '%s' after insert conflict.", key)
        return False
    raise SchemaRegistrationError(
        f"Failed to register parameter '{key}': {exc}"
    ) from exc


def _process_taxonomy_reviews(
    client: Client,
    snapshot: SchemaSnapshot,
    reviews: list[Any],
    original_proposals: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], bool]:
    mappings: list[dict[str, Any]] = []
    changed = False
    originals = {
        slugify(str(item.get("name") or item.get("slug") or "")): item
        for item in original_proposals
    }

    for review in reviews:
        if not isinstance(review, dict):
            continue
        decision = str(review.get("decision") or "").lower()
        proposed = review.get("proposed_entry") or {}
        proposed_name = (
            proposed.get("name")
            or proposed.get("slug")
            or ""
        )
        original = originals.get(slugify(str(proposed_name)), {})

        if decision == "approve":
            inserted_slugs, used_slug = _register_taxonomy_from_review(
                client, snapshot, review
            )
            changed = changed or bool(inserted_slugs)
            mappings.append(
                {
                    "proposed_entry": proposed_name or original.get("name"),
                    "action": "approve",
                    "maps_to": used_slug,
                    "newly_registered": bool(inserted_slugs),
                    "reason": review.get("reason"),
                }
            )
        elif decision == "replace":
            try:
                target = _resolve_taxonomy_mapping(snapshot, review)
            except SchemaRegistrationError as exc:
                mappings.append(
                    {
                        "proposed_entry": proposed_name or original.get("name"),
                        "action": "reject",
                        "maps_to": None,
                        "reason": str(exc),
                    }
                )
                continue
            mappings.append(
                {
                    "proposed_entry": proposed_name or original.get("name"),
                    "action": "replace",
                    "maps_to": target,
                    "maps_to_existing": True,
                    "reason": review.get("reason"),
                }
            )
        elif decision == "reject":
            mappings.append(
                {
                    "proposed_entry": proposed_name or original.get("name"),
                    "action": "reject",
                    "maps_to": None,
                    "reason": review.get("reason")
                    or "Taxonomy proposal was rejected.",
                }
            )
        elif decision == "needs_clarification":
            mappings.append(
                {
                    "proposed_entry": proposed_name or original.get("name"),
                    "action": "needs_clarification",
                    "maps_to": None,
                    "reason": review.get("reason")
                    or "Taxonomy proposal requires clarification.",
                }
            )
        else:
            mappings.append(
                {
                    "proposed_entry": proposed_name,
                    "action": "reject",
                    "maps_to": None,
                    "reason": f"Unknown review decision '{decision}'.",
                }
            )
    return mappings, changed


def _resolve_taxonomy_mapping(
    snapshot: SchemaSnapshot, review: dict[str, Any]
) -> str:
    approved = review.get("approved_entry") or {}
    slug = approved.get("slug") or slugify(str(approved.get("name") or ""))
    node = snapshot.get_taxonomy(slug=slug, name=approved.get("name"))
    if node is None:
        raise SchemaRegistrationError(
            f"Recommended taxonomy target '{slug or approved.get('name')}' "
            "does not exist."
        )
    return node.slug


def _register_taxonomy_from_review(
    client: Client, snapshot: SchemaSnapshot, review: dict[str, Any]
) -> tuple[list[str], str]:
    inserted: list[str] = []
    for parent_proposal in review.get("new_parent_proposals") or []:
        if not isinstance(parent_proposal, dict):
            continue
        parent_id = _resolve_parent_id_for_new_parent(
            snapshot, parent_proposal
        )
        slug = _register_taxonomy_node(
            client,
            snapshot,
            name=str(parent_proposal.get("name") or ""),
            slug=str(parent_proposal.get("slug") or "")
            or slugify(str(parent_proposal.get("name") or "")),
            entry_type=str(parent_proposal.get("entry_type") or "subcategory"),
            parent_id=parent_id,
            description=parent_proposal.get("description"),
            related_terms=parent_proposal.get("related_terms"),
        )
        if slug:
            inserted.append(slug)

    approved = review.get("approved_entry")
    if not isinstance(approved, dict):
        raise SchemaRegistrationError(
            "Approve decision is missing an approved_entry definition."
        )

    parent_info = approved.get("parent") or {}
    parent_id = _parent_id_from_approved_parent(snapshot, parent_info)
    if approved.get("entry_type") == "service_type" and not parent_id:
        cat_status = str(parent_info.get("subcategory_status") or "")
        if cat_status == "proposed":
            raise SchemaRegistrationError(
                "Cannot insert a service type under a nonexistent or "
                "unapproved parent."
            )

    slug = _register_taxonomy_node(
        client,
        snapshot,
        name=str(approved.get("name") or ""),
        slug=str(approved.get("slug") or "")
        or slugify(str(approved.get("name") or "")),
        entry_type=str(approved.get("entry_type") or "service_type"),
        parent_id=parent_id,
        description=approved.get("description"),
        related_terms=approved.get("related_terms"),
    )
    if slug:
        inserted.append(slug)
    return inserted, slug


def _resolve_parent_id_for_new_parent(
    snapshot: SchemaSnapshot, proposal: dict[str, Any]
) -> str | None:
    entry_type = str(proposal.get("entry_type") or "")
    if entry_type == "category":
        return None
    parent_category = proposal.get("parent_category")
    if not parent_category:
        return None
    node = snapshot.get_taxonomy(name=str(parent_category), slug=slugify(str(parent_category)))
    if node is None:
        raise SchemaRegistrationError(
            f"Cannot create subcategory under unknown category '{parent_category}'."
        )
    return node.id


def _parent_id_from_approved_parent(
    snapshot: SchemaSnapshot, parent_info: dict[str, Any]
) -> str | None:
    if not parent_info:
        return None
    subcategory = parent_info.get("subcategory")
    category = parent_info.get("category")
    subcategory_status = str(parent_info.get("subcategory_status") or "existing")
    category_status = str(parent_info.get("category_status") or "existing")

    if subcategory_status == "proposed" or category_status == "proposed":
        # Parents should already have been inserted from new_parent_proposals.
        if subcategory:
            node = snapshot.get_taxonomy(
                name=str(subcategory), slug=slugify(str(subcategory))
            )
            return node.id if node else None
        if category:
            node = snapshot.get_taxonomy(
                name=str(category), slug=slugify(str(category))
            )
            return node.id if node else None
        return None

    if subcategory:
        node = snapshot.get_taxonomy(
            name=str(subcategory), slug=slugify(str(subcategory))
        )
        if node is None:
            raise SchemaRegistrationError(
                f"Approved parent subcategory '{subcategory}' does not exist."
            )
        if category:
            cat = snapshot.get_taxonomy(
                name=str(category), slug=slugify(str(category))
            )
            if cat is None:
                raise SchemaRegistrationError(
                    f"Approved parent category '{category}' does not exist."
                )
            if node.parent_id and cat.id != node.parent_id:
                raise SchemaRegistrationError(
                    f"Subcategory '{subcategory}' does not belong to "
                    f"category '{category}'."
                )
        return node.id

    if category:
        node = snapshot.get_taxonomy(name=str(category), slug=slugify(str(category)))
        if node is None:
            raise SchemaRegistrationError(
                f"Approved parent category '{category}' does not exist."
            )
        return node.id
    return None


def _register_taxonomy_node(
    client: Client,
    snapshot: SchemaSnapshot,
    *,
    name: str,
    slug: str,
    entry_type: str,
    parent_id: str | None,
    description: Any = None,
    related_terms: Any = None,
) -> str:
    slug = slug or slugify(name)
    if not slug or not name:
        raise SchemaRegistrationError(
            "Cannot register a taxonomy entry without name and slug."
        )
    if entry_type not in ENTRY_TYPES:
        raise SchemaRegistrationError(
            f"Invalid taxonomy entry_type '{entry_type}'."
        )

    existing = snapshot.get_taxonomy(slug=slug, name=name)
    if existing:
        return existing.slug

    if entry_type == "service_type" and not parent_id:
        raise SchemaRegistrationError(
            f"Cannot insert service type '{name}' under a nonexistent parent."
        )
    if entry_type == "subcategory" and not parent_id:
        raise SchemaRegistrationError(
            f"Cannot insert subcategory '{name}' without an approved category."
        )

    row = {
        "name": name,
        "slug": slug,
        "entry_type": entry_type,
        "parent_id": parent_id,
        "description": description,
        "related_terms": as_list(related_terms),
        "is_active": True,
    }
    try:
        response = client.table("service_taxonomy").insert(row).execute()
    except Exception as exc:  # noqa: BLE001
        existing_row = (
            client.table("service_taxonomy")
            .select("id, parent_id, name, slug, description, entry_type, related_terms, is_active")
            .eq("slug", slug)
            .limit(1)
            .execute()
        )
        if existing_row.data:
            logger.info("Reusing existing taxonomy slug '%s' after insert conflict.", slug)
            _remember_taxonomy(snapshot, existing_row.data[0])
            return slug
        raise SchemaRegistrationError(
            f"Failed to register taxonomy '{slug}': {exc}"
        ) from exc

    if not response.data:
        raise SchemaRegistrationError(
            f"Insert of taxonomy '{slug}' returned no data."
        )
    _remember_taxonomy(snapshot, response.data[0])
    return slug


def _remember_taxonomy(snapshot: SchemaSnapshot, row: dict[str, Any]) -> None:
    node = TaxonomyNode(
        id=str(row.get("id")),
        parent_id=str(row["parent_id"]) if row.get("parent_id") else None,
        name=row.get("name") or "",
        slug=row.get("slug") or "",
        description=row.get("description"),
        entry_type=str(row.get("entry_type") or ""),
        related_terms=as_list(row.get("related_terms")),
        related_skills=as_list(row.get("related_skills")),
        is_active=bool(row.get("is_active", True)),
    )
    snapshot.taxonomy_by_id[node.id] = node
    if node.slug:
        snapshot.taxonomy_by_slug[node.slug] = node
        snapshot.taxonomy_by_slug[node.slug.lower()] = node
    if node.name:
        snapshot.taxonomy_by_name[node.name.lower()] = node

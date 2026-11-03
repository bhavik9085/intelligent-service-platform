"""Validate Provider Capabilities Agent responses against the approved taxonomy."""

from __future__ import annotations

from typing import Any

from workflow.snapshot import SchemaSnapshot, normalize_skill_name


class CapabilitiesValidationError(Exception):
    """Raised when a capabilities response fails structural or taxonomy checks."""


def validate_capabilities_structure(response: dict[str, Any]) -> None:
    status = response.get("status")
    if status == "approval_required":
        proposed_skills = response.get("proposed_skills")
        proposed_taxonomy = response.get("proposed_taxonomy_entries")
        has_skills = isinstance(proposed_skills, list) and len(proposed_skills) > 0
        has_taxonomy = (
            isinstance(proposed_taxonomy, list) and len(proposed_taxonomy) > 0
        )
        if has_skills == has_taxonomy:
            raise CapabilitiesValidationError(
                "approval_required must include exactly one of: "
                "non-empty proposed_skills or proposed_taxonomy_entries."
            )
        if has_skills:
            for index, item in enumerate(proposed_skills):
                if not isinstance(item, dict):
                    raise CapabilitiesValidationError(
                        f"proposed_skills[{index}] must be an object."
                    )
                if not str(item.get("service_type") or "").strip():
                    raise CapabilitiesValidationError(
                        f"proposed_skills[{index}].service_type is required."
                    )
                skill_name = str(
                    item.get("skill_name") or item.get("skill") or ""
                ).strip()
                if not skill_name:
                    raise CapabilitiesValidationError(
                        f"proposed_skills[{index}].skill_name is required."
                    )
        return

    if status not in {"collecting", "ready_for_review"}:
        raise CapabilitiesValidationError(
            f"Unexpected status '{status}'. "
            "Expected collecting, ready_for_review, or approval_required."
        )

    experience = response.get("experience")
    if not isinstance(experience, list):
        raise CapabilitiesValidationError("'experience' must be an array.")

    for index, item in enumerate(experience):
        if not isinstance(item, dict):
            raise CapabilitiesValidationError(
                f"experience[{index}] must be an object."
            )
        if not str(item.get("service_type") or "").strip():
            raise CapabilitiesValidationError(
                f"experience[{index}].service_type is required."
            )
        skills = item.get("skills")
        if skills is None:
            item["skills"] = []
        elif not isinstance(skills, list):
            raise CapabilitiesValidationError(
                f"experience[{index}].skills must be an array."
            )
        else:
            for s_index, skill in enumerate(skills):
                if not isinstance(skill, dict):
                    raise CapabilitiesValidationError(
                        f"experience[{index}].skills[{s_index}] must be an object."
                    )
                if not str(skill.get("skill_name") or "").strip():
                    raise CapabilitiesValidationError(
                        f"experience[{index}].skills[{s_index}].skill_name is required."
                    )

    if response.get("proposed_skills"):
        raise CapabilitiesValidationError(
            "Normal responses must not include proposed_skills. "
            "Use approval_required when skills need approval."
        )

    if status == "ready_for_review":
        if response.get("next_question") not in (None, ""):
            raise CapabilitiesValidationError(
                "ready_for_review responses must set next_question to null."
            )


def validate_experience_against_taxonomy(
    experience: list[dict[str, Any]],
    snapshot: SchemaSnapshot,
    *,
    require_complete: bool = False,
) -> list[dict[str, Any]]:
    """
    Normalize and validate experience entries against the approved taxonomy.

    Returns a cleaned experience list using canonical service_type / skill names.
    """
    cleaned: list[dict[str, Any]] = []

    for index, item in enumerate(experience):
        if not isinstance(item, dict):
            raise CapabilitiesValidationError(
                f"experience[{index}] must be an object."
            )

        raw_service = str(item.get("service_type") or "").strip()
        node = snapshot.get_taxonomy(slug=raw_service, name=raw_service)
        if node is None or node.entry_type != "service_type" or not node.is_active:
            raise CapabilitiesValidationError(
                f"Unknown or inactive service_type '{raw_service}'."
            )

        parent = (
            snapshot.taxonomy_by_id.get(node.parent_id) if node.parent_id else None
        )
        category = None
        subcategory = None
        if parent and parent.entry_type == "subcategory":
            subcategory = parent.slug
            grand = (
                snapshot.taxonomy_by_id.get(parent.parent_id)
                if parent.parent_id
                else None
            )
            if grand and grand.entry_type == "category":
                category = grand.slug
        elif parent and parent.entry_type == "category":
            category = parent.slug

        skills_out: list[dict[str, Any]] = []
        for s_index, skill in enumerate(item.get("skills") or []):
            if not isinstance(skill, dict):
                raise CapabilitiesValidationError(
                    f"experience[{index}].skills[{s_index}] must be an object."
                )
            raw_skill = str(skill.get("skill_name") or "").strip()
            canonical = snapshot.find_related_skill(node.slug, raw_skill)
            if canonical is None:
                raise CapabilitiesValidationError(
                    f"Skill '{raw_skill}' is not approved for service_type "
                    f"'{node.slug}'."
                )
            years = skill.get("years_experience")
            if years is not None and not _is_non_negative_number(years):
                raise CapabilitiesValidationError(
                    f"Invalid years_experience for skill '{canonical}'."
                )
            skills_out.append(
                {
                    "skill_name": canonical,
                    "years_experience": years,
                }
            )

        overall = item.get("overall_years_experience")
        if "overall_years_experience" not in item and "years_experience" in item:
            overall = item.get("years_experience")
        if overall is not None and not _is_non_negative_number(overall):
            raise CapabilitiesValidationError(
                f"Invalid overall_years_experience for service_type '{node.slug}'."
            )

        if require_complete and not skills_out:
            # Allowed: provider may only have service-level experience.
            pass

        cleaned.append(
            {
                "category": category or item.get("category"),
                "subcategory": subcategory or item.get("subcategory"),
                "service_type": node.slug,
                "overall_years_experience": overall,
                "experience_description": (
                    str(item.get("experience_description") or "").strip() or None
                ),
                "skills": skills_out,
            }
        )

    return cleaned


def format_capabilities_feedback(exc: CapabilitiesValidationError) -> str:
    return (
        "VALIDATION_FEEDBACK: The previous response failed backend validation. "
        f"{exc} Return corrected JSON only."
    )


def capabilities_proposal_fingerprint(response: dict[str, Any]) -> tuple:
    skills = response.get("proposed_skills") or []
    if isinstance(skills, list) and skills:
        skill_keys = tuple(
            sorted(
                (
                    str(item.get("service_type") or "").strip().lower(),
                    normalize_skill_name(
                        str(item.get("skill_name") or item.get("skill") or "")
                    ),
                )
                for item in skills
                if isinstance(item, dict)
            )
        )
        return ("skill", skill_keys)

    entries = response.get("proposed_taxonomy_entries") or []
    names = tuple(
        sorted(
            str(item.get("name") or "").strip().lower()
            for item in entries
            if isinstance(item, dict)
        )
    )
    types = tuple(
        sorted(
            str(item.get("entry_type") or "").strip().lower()
            for item in entries
            if isinstance(item, dict)
        )
    )
    return ("taxonomy", names, types)


def normalize_proposed_skills_for_approval(
    proposed_skills: list[Any],
) -> dict[str, list[dict[str, Any]]]:
    """Group provider proposed_skills by service_type for the Skill Approval Agent."""
    by_service: dict[str, list[dict[str, Any]]] = {}
    for item in proposed_skills:
        if not isinstance(item, dict):
            continue
        service_type = str(item.get("service_type") or "").strip()
        skill_name = str(
            item.get("skill_name") or item.get("skill") or ""
        ).strip()
        if not service_type or not skill_name:
            continue
        by_service.setdefault(service_type, []).append(
            {
                "skill": skill_name,
                "requirement": "preferred",
                "reason": item.get("reason"),
            }
        )
    return by_service


def apply_skill_decisions_to_experience(
    experience: list[dict[str, Any]],
    decisions_by_service: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Rewrite skill names using Skill Approval decisions where available."""
    alias_maps: dict[str, dict[str, str]] = {}
    for service_type, decisions in decisions_by_service.items():
        alias: dict[str, str] = {}
        for decision in decisions:
            proposed = normalize_skill_name(str(decision.get("proposed_skill") or ""))
            canonical = str(decision.get("canonical_skill") or "").strip()
            action = decision.get("decision")
            if not proposed:
                continue
            if (
                action
                in {
                    "reuse_existing",
                    "add_new",
                    "add_new_skill",
                    "add_association",
                }
                and canonical
            ):
                alias[proposed] = canonical
            elif action == "reject":
                alias[proposed] = ""
        alias_maps[service_type] = alias

    updated: list[dict[str, Any]] = []
    for item in experience:
        if not isinstance(item, dict):
            continue
        service_type = str(item.get("service_type") or "").strip()
        alias = alias_maps.get(service_type) or {}
        skills_out: list[dict[str, Any]] = []
        for skill in item.get("skills") or []:
            if not isinstance(skill, dict):
                continue
            raw = str(skill.get("skill_name") or "").strip()
            key = normalize_skill_name(raw)
            mapped = alias.get(key, raw)
            if not mapped:
                continue
            skills_out.append({**skill, "skill_name": mapped})
        updated.append({**item, "skills": skills_out})
    return updated


def _is_non_negative_number(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return value >= 0
    try:
        return float(value) >= 0
    except (TypeError, ValueError):
        return False

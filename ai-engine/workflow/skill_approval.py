"""Exact-match checks, Skill Approval processing, and related_skills updates."""

from __future__ import annotations

import logging
from typing import Any, Callable

from supabase import Client

from workflow.errors import SchemaRegistrationError, ValidationRetryExhausted
from workflow.limits import MAX_REVIEW_ATTEMPTS
from workflow.snapshot import (
    SchemaSnapshot,
    as_list,
    normalize_skill_name,
)

logger = logging.getLogger(__name__)

SkillApprovalFn = Callable[[dict[str, Any]], dict[str, Any]]
_ALLOWED_REQUIREMENTS = {"required", "preferred"}
_ALLOWED_DECISIONS = {"reuse_existing", "add_new", "reject"}


def process_proposed_skills(
    *,
    client: Client,
    snapshot: SchemaSnapshot,
    service_type: str,
    proposed_skills: list[dict[str, Any]],
    service_taxonomy_with_skills: str,
    customer_request: dict[str, Any] | None,
    run_approval: SkillApprovalFn,
) -> tuple[list[dict[str, Any]], bool]:
    """
    Resolve proposed skills for a service type.

    Returns
    -------
    decisions : list[dict]
        Backend-validated decisions with keys:
        proposed_skill, decision, canonical_skill, requirement, reason.
    skills_changed : bool
        True when related_skills were updated in the database.
    """
    proposals = [
        item for item in proposed_skills if isinstance(item, dict) and item.get("skill")
    ]
    if not proposals:
        return [], False

    node = snapshot.get_taxonomy(slug=service_type, name=service_type)
    if node is None or node.entry_type != "service_type":
        raise SchemaRegistrationError(
            f"Cannot process skills for unapproved service type '{service_type}'."
        )

    decisions: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []

    for proposal in proposals:
        skill_name = str(proposal.get("skill") or "").strip()
        requirement = _normalize_requirement(proposal.get("requirement"))
        existing = snapshot.find_related_skill(service_type, skill_name)
        if existing:
            decisions.append(
                {
                    "proposed_skill": skill_name,
                    "decision": "reuse_existing",
                    "canonical_skill": existing,
                    "requirement": requirement,
                    "reason": "Exact match found in related_skills for this service type.",
                }
            )
        else:
            unresolved.append(
                {
                    "skill": skill_name,
                    "requirement": requirement,
                    "reason": proposal.get("reason"),
                }
            )

    skills_changed = False
    if not unresolved:
        return decisions, skills_changed

    review = _run_approval_with_retries(
        run_approval,
        {
            "service_type": service_type,
            "proposed_skills": unresolved,
            "service_taxonomy": service_taxonomy_with_skills,
            "customer_request": customer_request or {},
        },
    )

    if review.get("status") == "error":
        raise SchemaRegistrationError(
            review.get("message")
            or "Skill Approval Agent rejected the service type."
        )

    review_service = str(review.get("service_type") or "").strip()
    if review_service:
        approved_node = snapshot.get_taxonomy(
            slug=review_service, name=review_service
        )
        if approved_node is None or approved_node.slug != node.slug:
            raise SchemaRegistrationError(
                f"Skill Approval returned unmatched service_type "
                f"'{review_service}'."
            )

    proposal_by_name = {
        normalize_skill_name(str(item.get("skill") or "")): item
        for item in unresolved
    }
    seen: set[str] = set()

    for item in review.get("decisions") or []:
        if not isinstance(item, dict):
            continue
        proposed = str(item.get("proposed_skill") or "").strip()
        key = normalize_skill_name(proposed)
        if not key or key in seen:
            continue
        seen.add(key)
        original = proposal_by_name.get(key, {})
        requirement = _normalize_requirement(
            original.get("requirement") or item.get("requirement")
        )
        decision = str(item.get("decision") or "").lower()
        if decision not in _ALLOWED_DECISIONS:
            decisions.append(
                {
                    "proposed_skill": proposed,
                    "decision": "reject",
                    "canonical_skill": None,
                    "requirement": requirement,
                    "reason": f"Unknown decision '{decision}'.",
                }
            )
            continue

        if decision == "reject":
            decisions.append(
                {
                    "proposed_skill": proposed,
                    "decision": "reject",
                    "canonical_skill": None,
                    "requirement": requirement,
                    "reason": item.get("reason") or "Proposal was rejected.",
                }
            )
            continue

        if decision == "reuse_existing":
            canonical = str(
                item.get("canonical_skill") or ""
            ).strip() or proposed
            existing = snapshot.find_related_skill(service_type, canonical)
            if existing is None:
                decisions.append(
                    {
                        "proposed_skill": proposed,
                        "decision": "reject",
                        "canonical_skill": None,
                        "requirement": requirement,
                        "reason": (
                            f"reuse_existing target '{canonical}' is not in "
                            f"related_skills for '{service_type}'."
                        ),
                    }
                )
                continue
            decisions.append(
                {
                    "proposed_skill": proposed,
                    "decision": "reuse_existing",
                    "canonical_skill": existing,
                    "requirement": requirement,
                    "reason": item.get("reason"),
                }
            )
            continue

        # add_new
        canonical = normalize_skill_name(
            str(item.get("canonical_skill") or proposed)
        )
        if not canonical:
            decisions.append(
                {
                    "proposed_skill": proposed,
                    "decision": "reject",
                    "canonical_skill": None,
                    "requirement": requirement,
                    "reason": "add_new decision missing a canonical skill name.",
                }
            )
            continue

        existing = snapshot.find_related_skill(service_type, canonical)
        if existing:
            decisions.append(
                {
                    "proposed_skill": proposed,
                    "decision": "reuse_existing",
                    "canonical_skill": existing,
                    "requirement": requirement,
                    "reason": (
                        item.get("reason")
                        or "Skill already present; treated as reuse_existing."
                    ),
                }
            )
            continue

        inserted = _append_related_skill(
            client, snapshot, service_type=service_type, skill=canonical
        )
        skills_changed = skills_changed or inserted
        decisions.append(
            {
                "proposed_skill": proposed,
                "decision": "add_new",
                "canonical_skill": canonical,
                "requirement": requirement,
                "reason": item.get("reason"),
                "newly_registered": inserted,
            }
        )

    # Any unresolved proposals not covered by the review are rejected.
    for key, original in proposal_by_name.items():
        if key in seen:
            continue
        decisions.append(
            {
                "proposed_skill": original.get("skill"),
                "decision": "reject",
                "canonical_skill": None,
                "requirement": _normalize_requirement(original.get("requirement")),
                "reason": "Skill Approval Agent did not return a decision.",
            }
        )

    return decisions, skills_changed


def apply_skills_to_request(
    response: dict[str, Any],
    *,
    required_skills: list[str],
    preferred_skills: list[str],
) -> dict[str, Any]:
    """
    Merge validated skill arrays into the refinement success response and
    clear the skill-extractor redirect flag.
    """
    updated = dict(response)
    request = dict(updated.get("updated_request") or {})
    parameters = dict(request.get("parameters") or {})

    parameters["required_skills"] = {
        "value": list(required_skills),
        "status": "collected" if required_skills else "not_collected",
    }
    parameters["preferred_skills"] = {
        "value": list(preferred_skills),
        "status": "collected" if preferred_skills else "not_collected",
    }

    request["parameters"] = parameters
    updated["updated_request"] = request
    updated["redirect_to_skill_extractor"] = False
    return updated


def build_final_skill_lists(
    *,
    extraction: dict[str, Any],
    decisions: list[dict[str, Any]],
    snapshot: SchemaSnapshot,
    service_type: str,
) -> tuple[list[str], list[str]]:
    """
    Combine extraction output with approval decisions into final skill lists.

    Only skills registered on the service type's related_skills are kept.
    Required skills take precedence over preferred skills.
    """
    required: list[str] = []
    preferred: list[str] = []
    seen: set[str] = set()

    def _add(skill: str, bucket: str) -> None:
        registered = snapshot.find_related_skill(service_type, skill)
        if registered is None:
            return
        key = normalize_skill_name(registered)
        if key in seen:
            return
        seen.add(key)
        if bucket == "required":
            required.append(registered)
        else:
            preferred.append(registered)

    for skill in extraction.get("required_skills") or []:
        if isinstance(skill, str) and skill.strip():
            _add(skill, "required")

    for skill in extraction.get("preferred_skills") or []:
        if isinstance(skill, str) and skill.strip():
            _add(skill, "preferred")

    for decision in decisions:
        if decision.get("decision") not in {"reuse_existing", "add_new"}:
            continue
        canonical = decision.get("canonical_skill")
        if not canonical:
            continue
        bucket = (
            "required"
            if decision.get("requirement") == "required"
            else "preferred"
        )
        _add(str(canonical), bucket)

    return required, preferred


def _normalize_requirement(value: Any) -> str:
    text = str(value or "required").strip().lower()
    if text in _ALLOWED_REQUIREMENTS:
        return text
    if text in {"mandatory", "essential", "must"}:
        return "required"
    if text in {"optional", "nice_to_have", "preference"}:
        return "preferred"
    return "required"


def _run_approval_with_retries(
    run_approval: SkillApprovalFn, payload: dict[str, Any]
) -> dict[str, Any]:
    last_error = "Skill Approval Agent returned an invalid response."
    attempt_payload = dict(payload)
    for attempt in range(1, MAX_REVIEW_ATTEMPTS + 1):
        try:
            result = run_approval(attempt_payload)
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            attempt_payload["validation_feedback"] = (
                "The previous Skill Approval call failed. "
                f"Return valid JSON with status=success. Error: {exc}"
            )
            logger.warning(
                "Skill Approval attempt %d/%d failed: %s",
                attempt,
                MAX_REVIEW_ATTEMPTS,
                exc,
            )
            continue

        errors = _validate_approval_shape(result)
        if not errors:
            return result
        last_error = "; ".join(errors)
        attempt_payload["validation_feedback"] = (
            "The previous Skill Approval response failed validation:\n"
            + "\n".join(f"- {e}" for e in errors)
        )

    raise ValidationRetryExhausted(
        f"Skill Approval Agent did not return a valid response: {last_error}"
    )


def _validate_approval_shape(result: Any) -> list[str]:
    if not isinstance(result, dict):
        return ["Approval response is not a JSON object."]
    status = result.get("status")
    if status == "error":
        if not result.get("error_code"):
            return ["error response is missing error_code."]
        return []
    if status != "success":
        return [
            f"Unexpected approval status '{status}'; expected 'success'."
        ]
    if not isinstance(result.get("decisions"), list):
        return ["decisions must be an array."]
    errors: list[str] = []
    for index, item in enumerate(result.get("decisions") or []):
        if not isinstance(item, dict):
            errors.append(f"decisions[{index}] must be an object.")
            continue
        decision = str(item.get("decision") or "").lower()
        if decision not in _ALLOWED_DECISIONS:
            errors.append(
                f"decisions[{index}].decision must be one of "
                f"{sorted(_ALLOWED_DECISIONS)}."
            )
        if decision != "reject" and not item.get("canonical_skill"):
            errors.append(
                f"decisions[{index}] requires canonical_skill for "
                f"decision '{decision}'."
            )
    return errors


def _append_related_skill(
    client: Client,
    snapshot: SchemaSnapshot,
    *,
    service_type: str,
    skill: str,
) -> bool:
    node = snapshot.get_taxonomy(slug=service_type, name=service_type)
    if node is None or node.entry_type != "service_type":
        raise SchemaRegistrationError(
            f"Cannot append skill to unknown service type '{service_type}'."
        )

    existing = snapshot.find_related_skill(service_type, skill)
    if existing:
        return False

    current = list(node.related_skills_list())
    current.append(skill)

    try:
        response = (
            client.table("service_taxonomy")
            .update({"related_skills": current})
            .eq("id", node.id)
            .execute()
        )
    except Exception as exc:  # noqa: BLE001
        raise SchemaRegistrationError(
            f"Failed to update related_skills for '{service_type}': {exc}"
        ) from exc

    if not response.data:
        raise SchemaRegistrationError(
            f"Update of related_skills for '{service_type}' returned no data."
        )

    node.related_skills = as_list(current)
    logger.info(
        "Appended skill '%s' to related_skills for service type '%s'.",
        skill,
        service_type,
    )
    return True

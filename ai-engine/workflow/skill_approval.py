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
_ALLOWED_DECISIONS = {
    "reuse_existing",
    "add_association",
    "add_new_skill",
    "reject",
}
_DECISION_ALIASES = {"add_new": "add_new_skill"}
_ACCEPT_DECISIONS = {"reuse_existing", "add_association", "add_new_skill"}
_ALLOWED_PROPOSAL_TYPES = {"new_skill", "skill_association"}


def process_proposed_skills(
    *,
    client: Client,
    snapshot: SchemaSnapshot,
    service_type: str,
    proposed_skills: list[dict[str, Any]],
    service_taxonomy_with_skills: str,
    customer_request: dict[str, Any] | None,
    run_approval: SkillApprovalFn,
    proposed_skill_associations: list[dict[str, Any]] | None = None,
    skill_registry: str | None = None,
) -> tuple[list[dict[str, Any]], bool]:
    """
    Resolve proposed skills and service-skill associations for a service type.

    Returns
    -------
    decisions : list[dict]
        Backend-validated decisions with keys:
        proposal_type, proposed_skill, decision, canonical_skill,
        requirement, relevance_score, reason.
    skills_changed : bool
        True when related_skills were updated in the database.
    """
    new_skill_proposals = [
        _normalize_proposal(item, default_type="new_skill")
        for item in proposed_skills
        if isinstance(item, dict) and str(item.get("skill") or "").strip()
    ]
    association_proposals = [
        _normalize_proposal(item, default_type="skill_association")
        for item in (proposed_skill_associations or [])
        if isinstance(item, dict) and str(item.get("skill") or "").strip()
    ]

    if not new_skill_proposals and not association_proposals:
        return [], False

    node = snapshot.get_taxonomy(slug=service_type, name=service_type)
    if node is None or node.entry_type != "service_type":
        raise SchemaRegistrationError(
            f"Cannot process skills for unapproved service type '{service_type}'."
        )

    decisions: list[dict[str, Any]] = []
    unresolved_new: list[dict[str, Any]] = []
    unresolved_assoc: list[dict[str, Any]] = []

    for proposal in new_skill_proposals:
        skill_name = proposal["skill"]
        requirement = proposal["requirement"]
        existing = snapshot.find_related_skill(service_type, skill_name)
        if existing:
            decisions.append(
                {
                    "proposal_type": "new_skill",
                    "proposed_skill": skill_name,
                    "decision": "reuse_existing",
                    "canonical_skill": existing,
                    "requirement": requirement,
                    "relevance_score": proposal.get("relevance_score"),
                    "reason": (
                        "Exact match found in related_skills for this service type."
                    ),
                }
            )
            continue

        global_match = snapshot.find_global_skill(skill_name)
        if global_match:
            # Existing global skill → treat as association, not a new skill.
            unresolved_assoc.append(
                {
                    "skill": global_match,
                    "requirement": requirement,
                    "relevance_score": proposal.get("relevance_score"),
                    "reason": proposal.get("reason")
                    or (
                        f"Skill '{global_match}' already exists globally; "
                        "evaluate as a service-skill association."
                    ),
                    "proposal_type": "skill_association",
                }
            )
            continue

        unresolved_new.append(
            {
                "skill": skill_name,
                "requirement": requirement,
                "relevance_score": proposal.get("relevance_score"),
                "reason": proposal.get("reason"),
                "proposal_type": "new_skill",
            }
        )

    for proposal in association_proposals:
        skill_name = proposal["skill"]
        requirement = proposal["requirement"]
        existing = snapshot.find_related_skill(service_type, skill_name)
        if existing:
            decisions.append(
                {
                    "proposal_type": "skill_association",
                    "proposed_skill": skill_name,
                    "decision": "reuse_existing",
                    "canonical_skill": existing,
                    "requirement": requirement,
                    "relevance_score": proposal.get("relevance_score"),
                    "reason": (
                        "Skill already associated with this service type."
                    ),
                }
            )
            continue

        global_match = snapshot.find_global_skill(skill_name)
        if global_match is None:
            # Unknown globally → treat as a new-skill proposal instead.
            unresolved_new.append(
                {
                    "skill": skill_name,
                    "requirement": requirement,
                    "relevance_score": proposal.get("relevance_score"),
                    "reason": proposal.get("reason")
                    or (
                        f"Skill '{skill_name}' is not in the global registry; "
                        "evaluate as a new skill."
                    ),
                    "proposal_type": "new_skill",
                }
            )
            continue

        unresolved_assoc.append(
            {
                "skill": global_match,
                "requirement": requirement,
                "relevance_score": proposal.get("relevance_score"),
                "reason": proposal.get("reason"),
                "proposal_type": "skill_association",
            }
        )

    skills_changed = False
    if not unresolved_new and not unresolved_assoc:
        return decisions, skills_changed

    approval_payload: dict[str, Any] = {
        "service_type": service_type,
        "proposed_skills": unresolved_new,
        "proposed_skill_associations": unresolved_assoc,
        "service_taxonomy": service_taxonomy_with_skills,
        "customer_request": customer_request or {},
    }
    if skill_registry:
        approval_payload["skill_registry"] = skill_registry

    review = _run_approval_with_retries(run_approval, approval_payload)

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
        for item in unresolved_new + unresolved_assoc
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
        relevance_score = _coerce_relevance_score(
            item.get("relevance_score", original.get("relevance_score"))
        )
        proposal_type = _normalize_proposal_type(
            item.get("proposal_type") or original.get("proposal_type"),
            default="new_skill",
        )
        decision = _normalize_decision(item.get("decision"))

        if decision not in _ALLOWED_DECISIONS:
            decisions.append(
                {
                    "proposal_type": proposal_type,
                    "proposed_skill": proposed,
                    "decision": "reject",
                    "canonical_skill": None,
                    "requirement": requirement,
                    "relevance_score": relevance_score,
                    "reason": f"Unknown decision '{item.get('decision')}'.",
                }
            )
            continue

        if decision == "reject":
            decisions.append(
                {
                    "proposal_type": proposal_type,
                    "proposed_skill": proposed,
                    "decision": "reject",
                    "canonical_skill": None,
                    "requirement": requirement,
                    "relevance_score": relevance_score,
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
                        "proposal_type": proposal_type,
                        "proposed_skill": proposed,
                        "decision": "reject",
                        "canonical_skill": None,
                        "requirement": requirement,
                        "relevance_score": relevance_score,
                        "reason": (
                            f"reuse_existing target '{canonical}' is not in "
                            f"related_skills for '{service_type}'."
                        ),
                    }
                )
                continue
            decisions.append(
                {
                    "proposal_type": proposal_type,
                    "proposed_skill": proposed,
                    "decision": "reuse_existing",
                    "canonical_skill": existing,
                    "requirement": requirement,
                    "relevance_score": relevance_score,
                    "reason": item.get("reason"),
                }
            )
            continue

        if decision == "add_association":
            canonical = str(
                item.get("canonical_skill") or ""
            ).strip() or proposed
            global_match = snapshot.find_global_skill(canonical)
            if global_match is None:
                decisions.append(
                    {
                        "proposal_type": proposal_type,
                        "proposed_skill": proposed,
                        "decision": "reject",
                        "canonical_skill": None,
                        "requirement": requirement,
                        "relevance_score": relevance_score,
                        "reason": (
                            f"add_association target '{canonical}' is not in "
                            "the global skill registry."
                        ),
                    }
                )
                continue

            existing = snapshot.find_related_skill(service_type, global_match)
            if existing:
                decisions.append(
                    {
                        "proposal_type": proposal_type,
                        "proposed_skill": proposed,
                        "decision": "reuse_existing",
                        "canonical_skill": existing,
                        "requirement": requirement,
                        "relevance_score": relevance_score,
                        "reason": (
                            item.get("reason")
                            or "Skill already associated; treated as reuse_existing."
                        ),
                    }
                )
                continue

            inserted = _append_related_skill(
                client, snapshot, service_type=service_type, skill=global_match
            )
            skills_changed = skills_changed or inserted
            decisions.append(
                {
                    "proposal_type": "skill_association",
                    "proposed_skill": proposed,
                    "decision": "add_association",
                    "canonical_skill": global_match,
                    "requirement": requirement,
                    "relevance_score": relevance_score,
                    "reason": item.get("reason"),
                    "newly_registered": inserted,
                }
            )
            continue

        # add_new_skill
        canonical = normalize_skill_name(
            str(item.get("canonical_skill") or proposed)
        )
        if not canonical:
            decisions.append(
                {
                    "proposal_type": proposal_type,
                    "proposed_skill": proposed,
                    "decision": "reject",
                    "canonical_skill": None,
                    "requirement": requirement,
                    "relevance_score": relevance_score,
                    "reason": "add_new_skill decision missing a canonical skill name.",
                }
            )
            continue

        existing = snapshot.find_related_skill(service_type, canonical)
        if existing:
            decisions.append(
                {
                    "proposal_type": proposal_type,
                    "proposed_skill": proposed,
                    "decision": "reuse_existing",
                    "canonical_skill": existing,
                    "requirement": requirement,
                    "relevance_score": relevance_score,
                    "reason": (
                        item.get("reason")
                        or "Skill already present; treated as reuse_existing."
                    ),
                }
            )
            continue

        global_match = snapshot.find_global_skill(canonical)
        if global_match:
            # Prefer association over creating a duplicate global skill.
            inserted = _append_related_skill(
                client, snapshot, service_type=service_type, skill=global_match
            )
            skills_changed = skills_changed or inserted
            decisions.append(
                {
                    "proposal_type": "skill_association",
                    "proposed_skill": proposed,
                    "decision": "add_association",
                    "canonical_skill": global_match,
                    "requirement": requirement,
                    "relevance_score": relevance_score,
                    "reason": (
                        item.get("reason")
                        or (
                            f"Global skill '{global_match}' already exists; "
                            "treated as add_association."
                        )
                    ),
                    "newly_registered": inserted,
                }
            )
            continue

        inserted = _append_related_skill(
            client, snapshot, service_type=service_type, skill=canonical
        )
        skills_changed = skills_changed or inserted
        decisions.append(
            {
                "proposal_type": "new_skill",
                "proposed_skill": proposed,
                "decision": "add_new_skill",
                "canonical_skill": canonical,
                "requirement": requirement,
                "relevance_score": relevance_score,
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
                "proposal_type": original.get("proposal_type") or "new_skill",
                "proposed_skill": original.get("skill"),
                "decision": "reject",
                "canonical_skill": None,
                "requirement": _normalize_requirement(original.get("requirement")),
                "relevance_score": _coerce_relevance_score(
                    original.get("relevance_score")
                ),
                "reason": "Skill Approval Agent did not return a decision.",
            }
        )

    return decisions, skills_changed


def apply_skills_to_request(
    response: dict[str, Any],
    *,
    required_skills: list[dict[str, Any]],
    preferred_skills: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Merge validated scored skill arrays into the refinement success response
    and clear the skill-extractor redirect flag.

    Each skill entry is stored as:
    {"skill": "<registered_id>", "relevance_score": <0-100>, "reason": "..."}.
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
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Combine extraction output with approval decisions into final scored skills.

    Only skills registered on the service type's related_skills are kept.
    Required skills take precedence over preferred skills.
    """
    required: list[dict[str, Any]] = []
    preferred: list[dict[str, Any]] = []
    seen: set[str] = set()

    def _add(
        skill: str,
        bucket: str,
        *,
        relevance_score: int | None,
        reason: Any,
    ) -> None:
        registered = snapshot.find_related_skill(service_type, skill)
        if registered is None:
            return
        key = normalize_skill_name(registered)
        if key in seen:
            return
        seen.add(key)
        if relevance_score is None:
            return
        entry = {
            "skill": registered,
            "relevance_score": relevance_score,
            "reason": str(reason or "").strip(),
        }
        if bucket == "required":
            required.append(entry)
        else:
            preferred.append(entry)

    for item in extraction.get("required_skills") or []:
        skill, score, reason = _skill_fields(item)
        if skill is not None and score is not None:
            _add(skill, "required", relevance_score=score, reason=reason)

    for item in extraction.get("preferred_skills") or []:
        skill, score, reason = _skill_fields(item)
        if skill is not None and score is not None:
            _add(skill, "preferred", relevance_score=score, reason=reason)

    for decision in decisions:
        if decision.get("decision") not in _ACCEPT_DECISIONS:
            continue
        canonical = decision.get("canonical_skill")
        if not canonical:
            continue
        bucket = (
            "required"
            if decision.get("requirement") == "required"
            else "preferred"
        )
        _add(
            str(canonical),
            bucket,
            relevance_score=_coerce_relevance_score(
                decision.get("relevance_score")
            ),
            reason=decision.get("reason"),
        )

    return required, preferred


def _skill_fields(value: Any) -> tuple[str | None, int | None, Any]:
    """Parse a scored skill object: {skill, relevance_score, reason}."""
    if not isinstance(value, dict):
        return None, None, None
    text = str(value.get("skill") or "").strip()
    return (
        text or None,
        _coerce_relevance_score(value.get("relevance_score")),
        value.get("reason"),
    )


def _normalize_proposal(
    item: dict[str, Any], *, default_type: str
) -> dict[str, Any]:
    return {
        "skill": str(item.get("skill") or "").strip(),
        "requirement": _normalize_requirement(item.get("requirement")),
        "relevance_score": _coerce_relevance_score(item.get("relevance_score")),
        "reason": item.get("reason"),
        "proposal_type": _normalize_proposal_type(
            item.get("proposal_type"), default=default_type
        ),
    }


def _normalize_requirement(value: Any) -> str:
    text = str(value or "required").strip().lower()
    if text in _ALLOWED_REQUIREMENTS:
        return text
    if text in {"mandatory", "essential", "must"}:
        return "required"
    if text in {"optional", "nice_to_have", "preference"}:
        return "preferred"
    return "required"


def _normalize_proposal_type(value: Any, *, default: str) -> str:
    text = str(value or "").strip().lower()
    if text in _ALLOWED_PROPOSAL_TYPES:
        return text
    return default


def _normalize_decision(value: Any) -> str:
    text = str(value or "").strip().lower()
    return _DECISION_ALIASES.get(text, text)


def _coerce_relevance_score(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        score = int(round(float(value)))
    except (TypeError, ValueError):
        return None
    if score < 0 or score > 100:
        return None
    return score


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
        decision = _normalize_decision(item.get("decision"))
        if decision not in _ALLOWED_DECISIONS:
            errors.append(
                f"decisions[{index}].decision must be one of "
                f"{sorted(_ALLOWED_DECISIONS)}."
            )
        else:
            item["decision"] = decision
        if decision != "reject" and not item.get("canonical_skill"):
            errors.append(
                f"decisions[{index}] requires canonical_skill for "
                f"decision '{decision}'."
            )
        proposal_type = str(item.get("proposal_type") or "").strip().lower()
        if proposal_type and proposal_type not in _ALLOWED_PROPOSAL_TYPES:
            errors.append(
                f"decisions[{index}].proposal_type must be one of "
                f"{sorted(_ALLOWED_PROPOSAL_TYPES)}."
            )
        score = item.get("relevance_score")
        if score is not None and score != "":
            coerced = _coerce_relevance_score(score)
            if coerced is None:
                errors.append(
                    f"decisions[{index}].relevance_score must be an integer "
                    "from 0 to 100 when provided."
                )
            else:
                item["relevance_score"] = coerced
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

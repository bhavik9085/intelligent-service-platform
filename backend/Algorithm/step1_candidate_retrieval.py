"""
Step 1: Provider Candidate Retrieval.

Loads a structured service request and returns active providers that offer
the requested service type exactly (via provider_capabilities.service_type_id
→ service_taxonomy.slug).

This stage intentionally does NOT apply suitability scoring, ranking, budget
filtering, skill eligibility filtering, or availability filtering.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from Algorithm.exceptions import (
    MatchingError,
    RequestNotFoundError,
    UnknownServiceTypeError,
)


@dataclass
class RequestMatchingContext:
    """Normalized request fields used by Step 1 (and later stages)."""

    service_request_id: str
    service_type: str
    service_type_id: str
    parameters: Dict[str, Any]
    delivery_type: Optional[str]
    latitude: Optional[float]
    longitude: Optional[float]
    required_skills: List[Dict[str, Any]]
    preferred_skills: List[Dict[str, Any]]
    matching_roles: Dict[str, str] = field(default_factory=dict)


@dataclass
class CapabilitySkill:
    skill_name: Optional[str]
    years_experience: Optional[float]
    experience_description: Optional[str] = None


@dataclass
class CandidateProvider:
    provider_id: str
    full_name: Optional[str]
    bio: Optional[str]
    latitude: Optional[float]
    longitude: Optional[float]
    service_radius_km: Optional[float]
    service_delivery_preference: Optional[str]
    is_active: bool
    preferred_budget_levels: List[str] = field(default_factory=list)
    capabilities: List[Dict[str, Any]] = field(default_factory=list)
    skills: List[Dict[str, Any]] = field(default_factory=list)
    experience: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class CandidateRetrievalResult:
    service_request_id: str
    service_type: str
    service_type_id: str
    delivery_type: Optional[str]
    latitude: Optional[float]
    longitude: Optional[float]
    required_skills: List[Dict[str, Any]]
    preferred_skills: List[Dict[str, Any]]
    candidates: List[CandidateProvider]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "service_request_id": self.service_request_id,
            "service_type": self.service_type,
            "service_type_id": self.service_type_id,
            "delivery_type": self.delivery_type,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "required_skills": self.required_skills,
            "preferred_skills": self.preferred_skills,
            "candidate_count": len(self.candidates),
            "candidates": [c.to_dict() for c in self.candidates],
        }


def _parameter_value(parameters: Dict[str, Any], key: str) -> Any:
    """Read value from {key: {value, status}} or a bare stored value."""
    entry = parameters.get(key)
    if isinstance(entry, dict) and "value" in entry:
        return entry.get("value")
    return entry


def _as_scored_skills(value: Any) -> List[Dict[str, Any]]:
    """Parse required/preferred skills as [{skill, relevance_score, reason}]."""
    if not isinstance(value, list):
        return []
    skills: List[Dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        skill = str(item.get("skill") or "").strip()
        if not skill:
            continue
        score_raw = item.get("relevance_score")
        try:
            score = int(round(float(score_raw)))
        except (TypeError, ValueError):
            continue
        if score < 0 or score > 100:
            continue
        entry: Dict[str, Any] = {
            "skill": skill,
            "relevance_score": score,
        }
        reason = str(item.get("reason") or "").strip()
        if reason:
            entry["reason"] = reason
        skills.append(entry)
    return skills


def skill_name(value: Any) -> str:
    """Return the skill identifier from a scored skill object."""
    if isinstance(value, dict):
        return str(value.get("skill") or "").strip()
    return ""


def _as_optional_float(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


_BUDGET_LEVELS = ("low", "medium", "high")


def _normalize_budget_levels(raw: Any) -> List[str]:
    """Normalize preferred_budget_levels to parameter_keys.budget values."""
    if raw is None:
        return []
    if isinstance(raw, str):
        values = [part.strip() for part in raw.strip("{}").split(",") if part.strip()]
    elif isinstance(raw, (list, tuple, set)):
        values = list(raw)
    else:
        return []

    allowed = set(_BUDGET_LEVELS)
    seen = {
        str(item or "").strip().lower()
        for item in values
        if str(item or "").strip().lower() in allowed
    }
    return [level for level in _BUDGET_LEVELS if level in seen]


def _load_service_request(client: Any, service_request_id: str) -> Dict[str, Any]:
    try:
        response = (
            client.table("service_requests")
            .select(
                "id, service_type, parameters, structured_request, "
                "required_skills, preferred_skills, latitude, longitude, status"
            )
            .eq("id", service_request_id)
            .limit(1)
            .execute()
        )
    except Exception as exc:
        raise MatchingError(
            f"Failed to load service request '{service_request_id}': {exc}",
            status_code=500,
        ) from exc

    rows = getattr(response, "data", None) or []
    if not rows:
        raise RequestNotFoundError(service_request_id)
    return rows[0]


def _resolve_parameters(row: Dict[str, Any]) -> Dict[str, Any]:
    parameters = row.get("parameters")
    if isinstance(parameters, dict) and parameters:
        return parameters

    structured = row.get("structured_request")
    if isinstance(structured, dict):
        updated = structured.get("updated_request")
        if isinstance(updated, dict):
            nested = updated.get("parameters")
            if isinstance(nested, dict):
                return nested
    return {}


def _resolve_service_type_slug(row: Dict[str, Any], parameters: Dict[str, Any]) -> str:
    column_value = row.get("service_type")
    if isinstance(column_value, str) and column_value.strip():
        return column_value.strip()

    param_value = _parameter_value(parameters, "service_type")
    if isinstance(param_value, str) and param_value.strip():
        return param_value.strip()

    raise MatchingError(
        "Service request has no service_type set.",
        status_code=400,
    )


def _resolve_location(
    row: Dict[str, Any], parameters: Dict[str, Any]
) -> tuple[Optional[float], Optional[float]]:
    lat = _as_optional_float(row.get("latitude"))
    lon = _as_optional_float(row.get("longitude"))
    if lat is not None and lon is not None:
        return lat, lon

    location = _parameter_value(parameters, "location")
    if isinstance(location, dict):
        return (
            _as_optional_float(location.get("latitude")),
            _as_optional_float(location.get("longitude")),
        )
    return None, None


def _resolve_skills(
    row: Dict[str, Any], parameters: Dict[str, Any], column: str, param_key: str
) -> List[Dict[str, Any]]:
    column_value = row.get(column)
    skills = _as_scored_skills(column_value)
    if skills:
        return skills
    return _as_scored_skills(_parameter_value(parameters, param_key))


def _lookup_taxonomy_service_type(
    client: Any, service_type_slug: str
) -> Dict[str, Any]:
    try:
        response = (
            client.table("service_taxonomy")
            .select("id, slug, name, entry_type, is_active")
            .eq("slug", service_type_slug)
            .eq("entry_type", "service_type")
            .limit(1)
            .execute()
        )
    except Exception as exc:
        raise MatchingError(
            f"Failed to resolve service type '{service_type_slug}': {exc}",
            status_code=500,
        ) from exc

    rows = getattr(response, "data", None) or []
    if not rows:
        raise UnknownServiceTypeError(service_type_slug)

    node = rows[0]
    if node.get("is_active") is False:
        raise UnknownServiceTypeError(service_type_slug)
    return node


def _load_capability_rows(client: Any, service_type_id: str) -> List[Dict[str, Any]]:
    try:
        response = (
            client.table("provider_capabilities")
            .select(
                "id, provider_id, service_type_id, skill_name, "
                "years_experience, experience_description"
            )
            .eq("service_type_id", service_type_id)
            .execute()
        )
    except Exception as exc:
        raise MatchingError(
            f"Failed to load provider capabilities: {exc}",
            status_code=500,
        ) from exc
    return list(getattr(response, "data", None) or [])


def _load_active_provider_profiles(
    client: Any, provider_ids: List[str]
) -> Dict[str, Dict[str, Any]]:
    if not provider_ids:
        return {}

    try:
        response = (
            client.table("provider_profiles")
            .select(
                "id, full_name, bio, latitude, longitude, service_radius_km, "
                "service_delivery_preference, preferred_budget_levels, "
                "is_active, experience_data"
            )
            .in_("id", provider_ids)
            .eq("is_active", True)
            .execute()
        )
    except Exception as exc:
        raise MatchingError(
            f"Failed to load provider profiles: {exc}",
            status_code=500,
        ) from exc

    profiles: Dict[str, Dict[str, Any]] = {}
    for row in getattr(response, "data", None) or []:
        provider_id = str(row.get("id") or "")
        if provider_id:
            profiles[provider_id] = row
    return profiles


def _build_candidates(
    *,
    capability_rows: List[Dict[str, Any]],
    profiles_by_id: Dict[str, Dict[str, Any]],
    service_type_slug: str,
) -> List[CandidateProvider]:
    caps_by_provider: Dict[str, List[Dict[str, Any]]] = {}
    for row in capability_rows:
        provider_id = str(row.get("provider_id") or "")
        if not provider_id or provider_id not in profiles_by_id:
            continue
        caps_by_provider.setdefault(provider_id, []).append(row)

    candidates: List[CandidateProvider] = []
    for provider_id, rows in caps_by_provider.items():
        profile = profiles_by_id[provider_id]
        skills: List[Dict[str, Any]] = []
        experience_description = None
        for row in rows:
            years = row.get("years_experience")
            skills.append(
                {
                    "skill_name": row.get("skill_name"),
                    "years_experience": float(years) if years is not None else None,
                }
            )
            if not experience_description and row.get("experience_description"):
                experience_description = row.get("experience_description")

        experience = [
            {
                "service_type": service_type_slug,
                "experience_description": experience_description,
                "skills": skills,
            }
        ]

        preferred_budget_levels = _normalize_budget_levels(
            profile.get("preferred_budget_levels")
        )
        candidates.append(
            CandidateProvider(
                provider_id=provider_id,
                full_name=profile.get("full_name"),
                bio=profile.get("bio"),
                latitude=_as_optional_float(profile.get("latitude")),
                longitude=_as_optional_float(profile.get("longitude")),
                service_radius_km=_as_optional_float(profile.get("service_radius_km")),
                service_delivery_preference=profile.get("service_delivery_preference"),
                is_active=bool(profile.get("is_active")),
                preferred_budget_levels=preferred_budget_levels,
                capabilities=[
                    {
                        "id": row.get("id"),
                        "service_type_id": row.get("service_type_id"),
                        "service_type": service_type_slug,
                        "skill_name": row.get("skill_name"),
                        "years_experience": (
                            float(row["years_experience"])
                            if row.get("years_experience") is not None
                            else None
                        ),
                        "experience_description": row.get("experience_description"),
                    }
                    for row in rows
                ],
                skills=skills,
                experience=experience,
            )
        )

    candidates.sort(key=lambda item: (item.full_name or "", item.provider_id))
    return candidates


def build_request_context(
    client: Any, service_request_id: str
) -> RequestMatchingContext:
    """Load and normalize request fields needed by the matching pipeline."""
    row = _load_service_request(client, service_request_id)
    parameters = _resolve_parameters(row)
    structured = row.get("structured_request")
    matching_roles = (
        structured.get("matching_roles", {})
        if isinstance(structured, dict)
        else {}
    )
    if not isinstance(matching_roles, dict):
        matching_roles = {}
    service_type = _resolve_service_type_slug(row, parameters)
    taxonomy = _lookup_taxonomy_service_type(client, service_type)
    latitude, longitude = _resolve_location(row, parameters)
    delivery_raw = _parameter_value(parameters, "delivery_type")
    delivery_type = (
        str(delivery_raw).strip()
        if isinstance(delivery_raw, str) and delivery_raw.strip()
        else None
    )

    return RequestMatchingContext(
        service_request_id=str(row.get("id") or service_request_id),
        service_type=service_type,
        service_type_id=str(taxonomy["id"]),
        parameters=parameters,
        delivery_type=delivery_type,
        latitude=latitude,
        longitude=longitude,
        required_skills=_resolve_skills(
            row, parameters, "required_skills", "required_skills"
        ),
        preferred_skills=_resolve_skills(
            row, parameters, "preferred_skills", "preferred_skills"
        ),
        matching_roles={str(k): str(v) for k, v in matching_roles.items()},
    )


def retrieve_provider_candidates(
    client: Any, service_request_id: str,
    *, context: Optional[RequestMatchingContext] = None,
) -> CandidateRetrievalResult:
    """
    Step 1 entry point: return active providers offering the requested service type.
    """
    context = context or build_request_context(client, service_request_id)
    capability_rows = _load_capability_rows(client, context.service_type_id)
    provider_ids = sorted(
        {
            str(row.get("provider_id"))
            for row in capability_rows
            if row.get("provider_id")
        }
    )
    profiles_by_id = _load_active_provider_profiles(client, provider_ids)
    candidates = _build_candidates(
        capability_rows=capability_rows,
        profiles_by_id=profiles_by_id,
        service_type_slug=context.service_type,
    )

    return CandidateRetrievalResult(
        service_request_id=context.service_request_id,
        service_type=context.service_type,
        service_type_id=context.service_type_id,
        delivery_type=context.delivery_type,
        latitude=context.latitude,
        longitude=context.longitude,
        required_skills=context.required_skills,
        preferred_skills=context.preferred_skills,
        candidates=candidates,
    )

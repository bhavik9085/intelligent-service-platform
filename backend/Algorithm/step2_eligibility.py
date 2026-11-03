"""
Step 2: eligibility shortlist from Step 1 candidates.

Hard filters (never shown to the customer):
  1. service type
  2. delivery type
  3. distance for in_person/hybrid: exclude if distance > radius + 10km

Soft filters (only when more than TARGET_MAX survive hard filters):
  4. availability during the job window
  5. required-skill relaxation toward a 5–10 provider shortlist

Soft-filtered providers are returned in excluded_candidates for UI display.
Distances are stored on each surviving candidate for later stages.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from Algorithm.exceptions import MatchingError
from Algorithm.step1_candidate_retrieval import (
    CandidateProvider,
    CandidateRetrievalResult,
    RequestMatchingContext,
    skill_name,
)

TARGET_MIN = 5
TARGET_MAX = 10
RADIUS_BUFFER_KM = 10.0

_DELIVERY_SUPPORTED = {
    "in_person": {"in_person", "hybrid"},
    "remote": {"remote", "hybrid"},
    "hybrid": {"hybrid", "in_person", "remote"},
}


@dataclass
class AnnotatedCandidate:
    provider: CandidateProvider
    distance_km: Optional[float] = None
    soft_reasons: List[str] = field(default_factory=list)

    def to_provider_dict(self) -> Dict[str, Any]:
        payload = self.provider.to_dict()
        payload["distance_km"] = self.distance_km
        return payload


@dataclass
class EligibilityResult:
    service_request_id: str
    service_type: str
    eligible_candidates: List[Dict[str, Any]]
    excluded_candidates: List[Dict[str, Any]]
    hard_excluded_count: int = 0
    applied_constraints: List[str] = field(default_factory=list)
    soft_steps_applied: List[str] = field(default_factory=list)
    skills_considered: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "service_request_id": self.service_request_id,
            "service_type": self.service_type,
            "applied_constraints": self.applied_constraints,
            "soft_steps_applied": self.soft_steps_applied,
            "skills_considered": self.skills_considered,
            "hard_excluded_count": self.hard_excluded_count,
            "eligible_count": len(self.eligible_candidates),
            "eligible_candidates": self.eligible_candidates,
            "excluded_count": len(self.excluded_candidates),
            "excluded_candidates": self.excluded_candidates,
            # Kept for API compatibility; Step 2 no longer uses an unknown bucket.
            "unknown_count": 0,
            "unknown_candidates": [],
        }


def _normalize_skill(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value or "").casefold())


def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dlat, dlon = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dlon / 2) ** 2
    )
    return radius * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _query_rows(
    client: Any, table: str, provider_id: str, columns: str
) -> List[Dict[str, Any]]:
    try:
        response = (
            client.table(table)
            .select(columns)
            .eq("provider_id", provider_id)
            .execute()
        )
        return list(getattr(response, "data", None) or [])
    except Exception as exc:
        raise MatchingError(
            f"Failed to load {table} for provider '{provider_id}': {exc}"
        ) from exc


def _parse_datetime(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if result.tzinfo is None:
        return None
    return result.astimezone(timezone.utc)


def _timing_value(context: RequestMatchingContext) -> Any:
    entry = context.parameters.get("timing")
    return entry.get("value") if isinstance(entry, dict) and "value" in entry else entry


def _has_strict_timing_interval(context: RequestMatchingContext) -> bool:
    value = _timing_value(context)
    if not isinstance(value, dict):
        return False
    start = _parse_datetime(value.get("start_datetime"))
    end = _parse_datetime(value.get("end_datetime"))
    return start is not None and end is not None and end > start


def _as_int(value: Any) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _covers_weekly_availability(
    start: datetime, end: datetime, slots: List[Dict[str, Any]]
) -> Optional[bool]:
    if not slots:
        return None

    timezones = {str(row.get("timezone") or "").strip() for row in slots}
    if len(timezones) != 1 or not next(iter(timezones)):
        return None
    try:
        tz = ZoneInfo(next(iter(timezones)))
    except (ZoneInfoNotFoundError, ValueError):
        return None

    local_start, local_end = start.astimezone(tz), end.astimezone(tz)
    cursor = local_start.date()
    last_day = (local_end - timedelta(microseconds=1)).date()

    while cursor <= last_day:
        day_slots = [
            row
            for row in slots
            if _as_int(row.get("day_of_week")) == cursor.weekday()
        ]
        valid: List[Tuple[time, time]] = []
        malformed = False
        for row in day_slots:
            try:
                begin = time.fromisoformat(str(row.get("start_time")))
                finish = time.fromisoformat(str(row.get("end_time")))
            except (TypeError, ValueError):
                malformed = True
                continue
            if row.get("is_available", True):
                valid.append((begin, finish))

        segment_start = max(
            local_start, datetime.combine(cursor, time.min, tzinfo=tz)
        )
        segment_end = min(
            local_end,
            datetime.combine(cursor + timedelta(days=1), time.min, tzinfo=tz),
        )
        covered = any(
            datetime.combine(cursor, begin, tzinfo=tz) <= segment_start
            and datetime.combine(cursor, finish, tzinfo=tz) >= segment_end
            for begin, finish in valid
        )
        if not covered:
            if malformed and not valid:
                return None
            return False
        cursor += timedelta(days=1)
    return True


def _availability_status(
    client: Any, provider_id: str, value: Any
) -> Tuple[str, Optional[str]]:
    """Return available | unavailable | unknown for soft availability filtering."""
    if not isinstance(value, dict):
        return "unknown", "No structured timing interval on the request."
    start = _parse_datetime(value.get("start_datetime"))
    end = _parse_datetime(value.get("end_datetime"))
    if start is None or end is None or end <= start:
        return "unknown", "Timing interval is missing, invalid, or timezone-naive."

    slots = _query_rows(
        client,
        "provider_availability",
        provider_id,
        "day_of_week, start_time, end_time, timezone, is_available",
    )
    schedule = _covers_weekly_availability(start, end, slots)
    if schedule is False:
        return "unavailable", "Requested interval falls outside saved weekly availability."

    for row in _query_rows(
        client, "provider_unavailability", provider_id, "start_datetime, end_datetime"
    ):
        block_start = _parse_datetime(row.get("start_datetime"))
        block_end = _parse_datetime(row.get("end_datetime"))
        if block_start is None or block_end is None:
            continue
        if block_start < end and start < block_end:
            return "unavailable", "Requested interval overlaps provider unavailability."

    for row in _query_rows(
        client,
        "service_bookings",
        provider_id,
        "status, start_datetime, end_datetime",
    ):
        status = row.get("status")
        if status not in ("confirmed", "in_progress"):
            continue
        booking_start = _parse_datetime(row.get("start_datetime"))
        booking_end = _parse_datetime(row.get("end_datetime"))
        if status == "in_progress":
            if booking_start is None:
                return "unknown", "In-progress booking has incomplete timing data."
            if booking_end is None:
                if booking_start < end:
                    return (
                        "unknown",
                        "In-progress booking has no bounded end time.",
                    )
                continue
            if booking_start < end and start < booking_end:
                return (
                    "unknown",
                    "In-progress booking overlaps the requested interval.",
                )
            continue
        if booking_start is None or booking_end is None:
            return "unknown", "Confirmed booking has incomplete timing data."
        if booking_start < end and start < booking_end:
            return "unavailable", "Requested interval overlaps a confirmed booking."

    if schedule is None:
        return "unknown", "Weekly availability is missing or cannot be interpreted."
    return "available", None


def _provider_skill_set(candidate: CandidateProvider) -> set[str]:
    return {
        _normalize_skill(cap.get("skill_name"))
        for cap in candidate.capabilities
        if cap.get("skill_name")
    }


def _required_skills_ranked(context: RequestMatchingContext) -> List[Dict[str, Any]]:
    """Required skills sorted by relevance ascending (least related first)."""
    skills = [
        entry
        for entry in (context.required_skills or [])
        if isinstance(entry, dict) and skill_name(entry)
    ]
    return sorted(
        skills,
        key=lambda item: (
            int(item.get("relevance_score") or 0),
            skill_name(item),
        ),
    )


def _has_all_skills(candidate: CandidateProvider, skills: List[Dict[str, Any]]) -> bool:
    owned = _provider_skill_set(candidate)
    return all(_normalize_skill(skill_name(item)) in owned for item in skills)


def _sort_by_distance(items: List[AnnotatedCandidate]) -> List[AnnotatedCandidate]:
    return sorted(
        items,
        key=lambda item: (
            item.distance_km is None,
            item.distance_km if item.distance_km is not None else math.inf,
            item.provider.full_name or "",
            item.provider.provider_id,
        ),
    )


def _is_onsite(context: RequestMatchingContext) -> bool:
    return context.delivery_type in ("in_person", "hybrid")


def _hard_filter(
    context: RequestMatchingContext,
    candidates: List[CandidateProvider],
) -> Tuple[List[AnnotatedCandidate], int, List[str]]:
    """Apply service type, delivery, and distance hard filters."""
    applied = ["service_type"]
    if context.delivery_type:
        applied.append("delivery_type")
    if _is_onsite(context):
        applied.append("location")

    survivors: List[AnnotatedCandidate] = []
    hard_excluded = 0

    for provider in candidates:
        if not provider.is_active:
            hard_excluded += 1
            continue

        if not any(
            str(cap.get("service_type_id")) == context.service_type_id
            for cap in provider.capabilities
        ):
            hard_excluded += 1
            continue

        if context.delivery_type:
            preference = provider.service_delivery_preference
            allowed = _DELIVERY_SUPPORTED.get(
                context.delivery_type, {context.delivery_type}
            )
            if preference is None or str(preference).strip() == "":
                hard_excluded += 1
                continue
            if preference not in allowed:
                hard_excluded += 1
                continue

        distance: Optional[float] = None
        if _is_onsite(context):
            if (
                context.latitude is None
                or context.longitude is None
                or provider.latitude is None
                or provider.longitude is None
                or provider.service_radius_km is None
            ):
                hard_excluded += 1
                continue
            distance = _distance_km(
                context.latitude,
                context.longitude,
                provider.latitude,
                provider.longitude,
            )
            max_range = float(provider.service_radius_km) + RADIUS_BUFFER_KM
            if distance > max_range:
                hard_excluded += 1
                continue
        elif (
            context.latitude is not None
            and context.longitude is not None
            and provider.latitude is not None
            and provider.longitude is not None
        ):
            # Still store distance for later stages when coords exist.
            distance = _distance_km(
                context.latitude,
                context.longitude,
                provider.latitude,
                provider.longitude,
            )

        survivors.append(
            AnnotatedCandidate(provider=provider, distance_km=distance)
        )

    return survivors, hard_excluded, applied


def _soft_availability(
    client: Any,
    context: RequestMatchingContext,
    pool: List[AnnotatedCandidate],
) -> Tuple[List[AnnotatedCandidate], List[AnnotatedCandidate]]:
    """
    Split into confirmed-available vs not-confirmed-available.

    For soft filtering, unknown schedules count as unavailable so we only keep
    providers we can positively verify for the requested window.
    """
    if not _has_strict_timing_interval(context):
        return list(pool), []

    timing = _timing_value(context)
    available: List[AnnotatedCandidate] = []
    unavailable: List[AnnotatedCandidate] = []
    for item in pool:
        status, reason = _availability_status(
            client, item.provider.provider_id, timing
        )
        if status == "available":
            available.append(item)
        else:
            item.soft_reasons = [
                reason
                or "Provider availability during the requested interval could not be confirmed."
            ]
            unavailable.append(item)
    return available, unavailable


def _soft_skills(
    context: RequestMatchingContext,
    pool: List[AnnotatedCandidate],
) -> Tuple[List[AnnotatedCandidate], List[AnnotatedCandidate], List[str]]:
    """
    Relax required skills from least relevant upward until the shortlist is
    near TARGET_MIN..TARGET_MAX, then optionally trim by distance.
    """
    ranked = _required_skills_ranked(context)
    if not ranked:
        selected = list(pool)
        if len(selected) > TARGET_MAX and _is_onsite(context):
            selected = _sort_by_distance(selected)[:TARGET_MAX]
        remaining = [
            item
            for item in pool
            if item.provider.provider_id
            not in {s.provider.provider_id for s in selected}
        ]
        for item in remaining:
            item.soft_reasons = [
                "Not selected after skill shortlisting (no required skills on request)."
            ]
        return selected, remaining, []

    considered = list(ranked)
    selected: List[AnnotatedCandidate] = []
    while True:
        matched = [item for item in pool if _has_all_skills(item.provider, considered)]
        if TARGET_MIN <= len(matched) <= TARGET_MAX:
            selected = matched
            break
        if len(matched) > TARGET_MAX:
            if _is_onsite(context):
                selected = _sort_by_distance(matched)[:TARGET_MAX]
            else:
                selected = matched
            break
        # len(matched) < TARGET_MIN
        if len(considered) <= 1:
            selected = matched
            break
        # Drop least related skill from the filter only.
        considered = considered[1:]

    selected_ids = {item.provider.provider_id for item in selected}
    soft_excluded: List[AnnotatedCandidate] = []
    considered_names = [skill_name(item) for item in considered]
    for item in pool:
        if item.provider.provider_id in selected_ids:
            continue
        missing = [
            skill_name(skill)
            for skill in considered
            if _normalize_skill(skill_name(skill))
            not in _provider_skill_set(item.provider)
        ]
        if missing:
            item.soft_reasons = [
                "Missing required skills under current filter: " + ", ".join(missing)
            ]
        else:
            item.soft_reasons = [
                "Not among the nearest providers kept after skill shortlisting."
            ]
        soft_excluded.append(item)

    return selected, soft_excluded, considered_names


def _finalize(
    selected: List[AnnotatedCandidate],
    soft_excluded: List[AnnotatedCandidate],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    eligible = [item.to_provider_dict() for item in selected]
    excluded = [
        {
            "provider": item.to_provider_dict(),
            "reasons": item.soft_reasons
            or ["Excluded by soft eligibility filtering."],
        }
        for item in soft_excluded
    ]
    return eligible, excluded


def evaluate_provider_eligibility(
    client: Any,
    context: RequestMatchingContext,
    retrieval: CandidateRetrievalResult,
) -> EligibilityResult:
    """Build a 5–10 provider shortlist using hard then soft filters."""
    hard_survivors, hard_excluded_count, applied = _hard_filter(
        context, retrieval.candidates
    )
    soft_steps: List[str] = []
    skills_considered: List[str] = [
        skill_name(item) for item in _required_skills_ranked(context)
    ]

    # Soft filters only run when hard survivors exceed TARGET_MAX.
    if len(hard_survivors) <= TARGET_MAX:
        eligible, excluded = _finalize(hard_survivors, [])
        return EligibilityResult(
            service_request_id=retrieval.service_request_id,
            service_type=retrieval.service_type,
            eligible_candidates=eligible,
            excluded_candidates=excluded,
            hard_excluded_count=hard_excluded_count,
            applied_constraints=applied,
            soft_steps_applied=soft_steps,
            skills_considered=skills_considered,
        )

    soft_steps.append("availability")
    available, unavailable = _soft_availability(client, context, hard_survivors)
    selected: List[AnnotatedCandidate]
    soft_excluded: List[AnnotatedCandidate]

    if TARGET_MIN <= len(available) <= TARGET_MAX:
        selected = available
        soft_excluded = unavailable
    elif len(available) < TARGET_MIN:
        combined = available + unavailable
        if len(combined) > TARGET_MAX:
            if _is_onsite(context):
                # Add nearest unavailable until we reach TARGET_MIN, then stop.
                need = TARGET_MIN - len(available)
                nearest = _sort_by_distance(unavailable)[: max(need, 0)]
                readded_ids = {item.provider.provider_id for item in nearest}
                for item in nearest:
                    item.soft_reasons = []
                selected = available + nearest
                soft_excluded = [
                    item
                    for item in unavailable
                    if item.provider.provider_id not in readded_ids
                ]
            else:
                # Remote: continue to skills with the full available+unavailable list.
                soft_steps.append("required_skills")
                selected, soft_excluded, skills_considered = _soft_skills(
                    context, combined
                )
        else:
            # Combined shortlist already within/under TARGET_MAX.
            selected = combined
            soft_excluded = []
            for item in unavailable:
                item.soft_reasons = []
    else:
        # More than TARGET_MAX available → skill relaxation.
        soft_steps.append("required_skills")
        selected, skill_excluded, skills_considered = _soft_skills(
            context, available
        )
        soft_excluded = unavailable + skill_excluded

    eligible, excluded = _finalize(selected, soft_excluded)
    return EligibilityResult(
        service_request_id=retrieval.service_request_id,
        service_type=retrieval.service_type,
        eligible_candidates=eligible,
        excluded_candidates=excluded,
        hard_excluded_count=hard_excluded_count,
        applied_constraints=applied,
        soft_steps_applied=soft_steps,
        skills_considered=skills_considered,
    )


def filter_provider_candidates(
    client: Any,
    retrieval: CandidateRetrievalResult,
    context: RequestMatchingContext,
) -> EligibilityResult:
    return evaluate_provider_eligibility(client, context, retrieval)

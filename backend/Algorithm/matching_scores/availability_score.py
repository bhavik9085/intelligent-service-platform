"""
Availability Scorer.

Binary suitability for whether a provider has at least one valid service
*start* time inside the customer's requested timing window.

Uses:
  - provider_availability (weekly schedule, provider timezone)
  - provider_unavailability (blocked absolute intervals)
  - service_bookings (busy absolute intervals for blocking statuses)

Does not consider service duration, mutate schedules, or eliminate providers.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

logger = logging.getLogger(__name__)

STATUS_AVAILABLE = "available"
STATUS_UNAVAILABLE = "unavailable"
STATUS_MISSING_TIMING = "missing_timing"
STATUS_MISSING_PROVIDER_AVAILABILITY = "missing_provider_availability"
STATUS_INVALID_TIMEZONE = "invalid_timezone"
STATUS_INSUFFICIENT_DATA = "insufficient_data"

BLOCKING_BOOKING_STATUSES = frozenset(
    {
        "pending",
        "confirmed",
        "in_progress",
        "awaiting_customer_confirmation",
    }
)

IGNORED_BOOKING_STATUSES = frozenset(
    {
        "cancelled",
        "rejected",
        "completed",
    }
)

Interval = Tuple[datetime, datetime]


@dataclass(frozen=True)
class AvailabilityScoreResult:
    """Availability-factor score for one provider."""

    provider_id: str
    availability_score: Optional[float]
    scoring_status: str
    timezone: Optional[str] = None
    has_weekly_availability: bool = False
    blocking_unavailability_count: int = 0
    blocking_booking_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "availability_score": self.availability_score,
            "scoring_status": self.scoring_status,
            "timezone": self.timezone,
            "has_weekly_availability": self.has_weekly_availability,
            "blocking_unavailability_count": self.blocking_unavailability_count,
            "blocking_booking_count": self.blocking_booking_count,
        }


def _result(
    provider_id: str,
    *,
    score: Optional[float],
    status: str,
    timezone_name: Optional[str] = None,
    has_weekly_availability: bool = False,
    blocking_unavailability_count: int = 0,
    blocking_booking_count: int = 0,
) -> AvailabilityScoreResult:
    return AvailabilityScoreResult(
        provider_id=str(provider_id or ""),
        availability_score=score,
        scoring_status=status,
        timezone=timezone_name,
        has_weekly_availability=has_weekly_availability,
        blocking_unavailability_count=blocking_unavailability_count,
        blocking_booking_count=blocking_booking_count,
    )


def parse_aware_datetime(value: Any) -> Optional[datetime]:
    """Parse an ISO datetime that already carries an explicit timezone."""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return None
        return value.astimezone(timezone.utc)
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc)


def extract_timing_window(
    timing: Any,
) -> Tuple[Optional[datetime], Optional[datetime], Optional[str]]:
    """
    Read customer start window from a timing object / parameter entry.

    Returns (window_start_utc, window_end_utc, error_status).
    error_status is set when timing is missing or insufficient.
    """
    value = timing
    if isinstance(timing, Mapping) and "value" in timing:
        value = timing.get("value")
    if not isinstance(value, Mapping):
        return None, None, STATUS_MISSING_TIMING

    start = parse_aware_datetime(value.get("start_datetime"))
    end = parse_aware_datetime(value.get("end_datetime"))
    if start is None or end is None:
        return None, None, STATUS_MISSING_TIMING
    if end < start:
        return None, None, STATUS_MISSING_TIMING
    return start, end, None


def _as_int(value: Any) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _parse_clock(value: Any) -> Optional[time]:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if "." in text:
        text = text.split(".", 1)[0]
    try:
        return time.fromisoformat(text)
    except ValueError:
        return None


def _resolve_zone(tz_name: str) -> Optional[ZoneInfo]:
    name = (tz_name or "").strip()
    if not name:
        return None
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return None


def _provider_timezone(
    weekly_slots: Sequence[Mapping[str, Any]],
) -> Tuple[Optional[str], Optional[ZoneInfo], Optional[str]]:
    names = {str(row.get("timezone") or "").strip() for row in weekly_slots}
    if len(names) != 1:
        return None, None, STATUS_INVALID_TIMEZONE
    name = next(iter(names))
    zone = _resolve_zone(name)
    if zone is None:
        return None, None, STATUS_INVALID_TIMEZONE
    return name, zone, None


def _merge_intervals(intervals: Sequence[Interval]) -> List[Interval]:
    if not intervals:
        return []
    ordered = sorted(intervals, key=lambda item: (item[0], item[1]))
    merged: List[Interval] = [ordered[0]]
    for start, end in ordered[1:]:
        last_start, last_end = merged[-1]
        if start <= last_end:
            merged[-1] = (last_start, max(last_end, end))
        else:
            merged.append((start, end))
    return [(start, end) for start, end in merged if start < end]


def _clip_intervals(
    intervals: Sequence[Interval], window_start: datetime, window_end: datetime
) -> List[Interval]:
    clipped: List[Interval] = []
    for start, end in intervals:
        left = max(start, window_start)
        right = min(end, window_end)
        if left < right:
            clipped.append((left, right))
    return clipped


def _subtract_intervals(
    free: Sequence[Interval], blocked: Sequence[Interval]
) -> List[Interval]:
    current = list(free)
    for block_start, block_end in blocked:
        if block_start >= block_end:
            continue
        next_free: List[Interval] = []
        for free_start, free_end in current:
            if block_end <= free_start or block_start >= free_end:
                next_free.append((free_start, free_end))
                continue
            if free_start < block_start:
                next_free.append((free_start, block_start))
            if block_end < free_end:
                next_free.append((block_end, free_end))
        current = next_free
    return [(start, end) for start, end in current if start < end]


def _point_window(instant: datetime) -> Interval:
    """Degenerate customer window collapsed to a checkable half-open point."""
    return instant, instant + timedelta(microseconds=1)


def _customer_search_window(
    window_start: datetime, window_end: datetime
) -> Interval:
    if window_end == window_start:
        return _point_window(window_start)
    return window_start, window_end


def _weekly_open_intervals(
    *,
    window_start: datetime,
    window_end: datetime,
    weekly_slots: Sequence[Mapping[str, Any]],
    tz: ZoneInfo,
) -> Tuple[Optional[List[Interval]], Optional[str], bool]:
    """
    Expand weekly availability into absolute UTC intervals overlapping the
    customer window. Intervals are start-inclusive / end-exclusive.
    """
    available_rows = [
        row
        for row in weekly_slots
        if bool(row.get("is_available", True))
    ]
    if not available_rows:
        return None, STATUS_MISSING_PROVIDER_AVAILABILITY, False

    parsed_slots: List[Tuple[int, time, time]] = []
    for row in available_rows:
        day = _as_int(row.get("day_of_week"))
        begin = _parse_clock(row.get("start_time"))
        finish = _parse_clock(row.get("end_time"))
        if day is None or begin is None or finish is None or finish <= begin:
            continue
        if day < 0 or day > 6:
            continue
        parsed_slots.append((day, begin, finish))

    if not parsed_slots:
        return None, STATUS_INSUFFICIENT_DATA, False

    local_start = window_start.astimezone(tz)
    local_end_exclusive = window_end.astimezone(tz)
    if local_end_exclusive <= local_start:
        return [], None, True

    # Cover every local calendar day that can contribute a start time.
    cursor = local_start.date()
    last_day = (local_end_exclusive - timedelta(microseconds=1)).date()
    open_intervals: List[Interval] = []

    while cursor <= last_day:
        weekday = cursor.weekday()
        for day, begin, finish in parsed_slots:
            if day != weekday:
                continue
            slot_start = datetime.combine(cursor, begin, tzinfo=tz).astimezone(
                timezone.utc
            )
            slot_end = datetime.combine(cursor, finish, tzinfo=tz).astimezone(
                timezone.utc
            )
            open_intervals.append((slot_start, slot_end))
        cursor += timedelta(days=1)

    # Empty open_intervals means the schedule exists but does not cover the
    # requested window → caller scores 0, not null.
    return _merge_intervals(open_intervals), None, True


def _absolute_intervals(
    rows: Sequence[Mapping[str, Any]],
    *,
    start_key: str = "start_datetime",
    end_key: str = "end_datetime",
) -> List[Interval]:
    intervals: List[Interval] = []
    for row in rows:
        start = parse_aware_datetime(row.get(start_key))
        end = parse_aware_datetime(row.get(end_key))
        if start is None or end is None or end <= start:
            continue
        intervals.append((start, end))
    return _merge_intervals(intervals)


def _blocking_booking_intervals(
    bookings: Sequence[Mapping[str, Any]],
) -> Tuple[List[Interval], int]:
    blocking_rows: List[Mapping[str, Any]] = []
    for row in bookings:
        status = str(row.get("status") or "").strip().casefold()
        if status in IGNORED_BOOKING_STATUSES:
            continue
        if status not in BLOCKING_BOOKING_STATUSES:
            continue
        blocking_rows.append(row)
    intervals = _absolute_intervals(blocking_rows)
    return intervals, len(intervals)


def score_provider_availability(
    *,
    provider_id: str,
    timing: Any,
    weekly_slots: Sequence[Mapping[str, Any]] | None = None,
    unavailability: Sequence[Mapping[str, Any]] | None = None,
    bookings: Sequence[Mapping[str, Any]] | None = None,
) -> AvailabilityScoreResult:
    """
    Score one provider: 100 if any free start exists in the window, else 0.
    Returns null score when timing or schedule data is insufficient.
    """
    pid = str(provider_id or "")
    window_start, window_end, timing_error = extract_timing_window(timing)
    if timing_error or window_start is None or window_end is None:
        return _result(pid, score=None, status=timing_error or STATUS_MISSING_TIMING)

    slots = list(weekly_slots or [])
    if not slots:
        return _result(
            pid, score=None, status=STATUS_MISSING_PROVIDER_AVAILABILITY
        )

    tz_name, tz, tz_error = _provider_timezone(slots)
    if tz_error or tz is None:
        return _result(
            pid,
            score=None,
            status=tz_error or STATUS_INVALID_TIMEZONE,
            has_weekly_availability=bool(slots),
        )

    search_start, search_end = _customer_search_window(window_start, window_end)
    open_intervals, open_error, has_weekly = _weekly_open_intervals(
        window_start=search_start,
        window_end=search_end,
        weekly_slots=slots,
        tz=tz,
    )
    if open_error:
        return _result(
            pid,
            score=None,
            status=open_error,
            timezone_name=tz_name,
            has_weekly_availability=has_weekly,
        )

    free = _clip_intervals(open_intervals or [], search_start, search_end)

    unavail_intervals = _absolute_intervals(list(unavailability or []))
    booking_intervals, booking_count = _blocking_booking_intervals(
        list(bookings or [])
    )
    # Count only blocks that actually intersect the search window.
    blocking_unavail = _clip_intervals(
        unavail_intervals, search_start, search_end
    )
    blocking_bookings = _clip_intervals(
        booking_intervals, search_start, search_end
    )

    free = _subtract_intervals(free, blocking_unavail)
    free = _subtract_intervals(free, blocking_bookings)

    if free:
        return _result(
            pid,
            score=100.0,
            status=STATUS_AVAILABLE,
            timezone_name=tz_name,
            has_weekly_availability=True,
            blocking_unavailability_count=len(blocking_unavail),
            blocking_booking_count=len(blocking_bookings),
        )

    return _result(
        pid,
        score=0.0,
        status=STATUS_UNAVAILABLE,
        timezone_name=tz_name,
        has_weekly_availability=True,
        blocking_unavailability_count=len(blocking_unavail),
        blocking_booking_count=len(blocking_bookings),
    )


def score_providers_availability(
    *,
    timing: Any,
    provider_ids: Sequence[str],
    weekly_by_provider: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
    unavailability_by_provider: Mapping[str, Sequence[Mapping[str, Any]]]
    | None = None,
    bookings_by_provider: Mapping[str, Sequence[Mapping[str, Any]]]
    | None = None,
) -> Dict[str, AvailabilityScoreResult]:
    """Score a pool of providers against the same customer timing window."""
    weekly_map = weekly_by_provider or {}
    unavail_map = unavailability_by_provider or {}
    booking_map = bookings_by_provider or {}
    results: Dict[str, AvailabilityScoreResult] = {}
    for provider_id in provider_ids:
        pid = str(provider_id or "").strip()
        if not pid:
            continue
        results[pid] = score_provider_availability(
            provider_id=pid,
            timing=timing,
            weekly_slots=weekly_map.get(pid) or [],
            unavailability=unavail_map.get(pid) or [],
            bookings=booking_map.get(pid) or [],
        )
    return results


def _empty_provider_map(provider_ids: Sequence[str]) -> Dict[str, List[Dict[str, Any]]]:
    return {str(pid): [] for pid in provider_ids if str(pid).strip()}


def _index_rows_by_provider(
    rows: Sequence[Mapping[str, Any]],
    provider_ids: Sequence[str],
) -> Dict[str, List[Dict[str, Any]]]:
    indexed = _empty_provider_map(provider_ids)
    allowed = set(indexed)
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        pid = str(row.get("provider_id") or "").strip()
        if pid not in allowed:
            continue
        indexed[pid].append(dict(row))
    return indexed


def _query_provider_rows(
    client: Any,
    table: str,
    provider_ids: Sequence[str],
    columns: str,
) -> Dict[str, List[Dict[str, Any]]]:
    ids = [str(pid).strip() for pid in provider_ids if str(pid).strip()]
    if not ids:
        return {}
    try:
        response = (
            client.table(table)
            .select(columns)
            .in_("provider_id", ids)
            .execute()
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to load %s for availability scoring: %s", table, exc)
        return _empty_provider_map(ids)
    return _index_rows_by_provider(
        getattr(response, "data", None) or [], ids
    )


def load_provider_availability_rows(
    client: Any, provider_ids: Sequence[str]
) -> Dict[str, List[Dict[str, Any]]]:
    return _query_provider_rows(
        client,
        "provider_availability",
        provider_ids,
        "provider_id, day_of_week, start_time, end_time, timezone, is_available",
    )


def load_provider_unavailability_rows(
    client: Any, provider_ids: Sequence[str]
) -> Dict[str, List[Dict[str, Any]]]:
    return _query_provider_rows(
        client,
        "provider_unavailability",
        provider_ids,
        "provider_id, start_datetime, end_datetime, timezone, reason",
    )


def load_provider_booking_rows(
    client: Any, provider_ids: Sequence[str]
) -> Dict[str, List[Dict[str, Any]]]:
    return _query_provider_rows(
        client,
        "service_bookings",
        provider_ids,
        "provider_id, status, start_datetime, end_datetime",
    )


def load_availability_inputs(
    client: Any, provider_ids: Sequence[str]
) -> Dict[str, Dict[str, List[Dict[str, Any]]]]:
    """Batch-load all tables needed by the availability scorer."""
    return {
        "weekly_by_provider": load_provider_availability_rows(client, provider_ids),
        "unavailability_by_provider": load_provider_unavailability_rows(
            client, provider_ids
        ),
        "bookings_by_provider": load_provider_booking_rows(client, provider_ids),
    }

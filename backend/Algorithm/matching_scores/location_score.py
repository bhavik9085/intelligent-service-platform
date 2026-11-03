"""
Location Scorer.

Relative geographical suitability for eligible providers based on Haversine
distance from the customer. Nearest providers score higher within the pool:

    S_L = 100 * (1 - d_i / d_max)

Location scoring applies to in_person and hybrid delivery. Remote jobs are
not applicable. Service-radius eligibility is handled in Step 2 and is not
re-checked here.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence

EARTH_RADIUS_KM = 6371.0

STATUS_CALCULATED = "calculated"
STATUS_NOT_APPLICABLE = "not_applicable"
STATUS_MISSING_CUSTOMER_COORDINATES = "missing_customer_coordinates"
STATUS_MISSING_PROVIDER_COORDINATES = "missing_provider_coordinates"
STATUS_INVALID_COORDINATES = "invalid_coordinates"
STATUS_NO_COMPARABLE_DISTANCES = "no_comparable_distances"

_LOCATION_APPLICABLE_DELIVERY = frozenset({"in_person", "hybrid"})


@dataclass(frozen=True)
class LocationScoreResult:
    provider_id: str
    location_score: Optional[float]
    distance_km: Optional[float]
    scoring_status: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "location_score": self.location_score,
            "distance_km": self.distance_km,
            "scoring_status": self.scoring_status,
        }


def _clamp_score(value: float) -> float:
    return max(0.0, min(100.0, round(value, 4)))


def parse_coordinate(raw: Any) -> Optional[float]:
    """Parse a latitude/longitude value; reject non-finite / non-numeric."""
    if raw is None or isinstance(raw, bool):
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value):
        return None
    return value


def validate_latitude(value: Optional[float]) -> Optional[float]:
    if value is None or value < -90.0 or value > 90.0:
        return None
    return value


def validate_longitude(value: Optional[float]) -> Optional[float]:
    if value is None or value < -180.0 or value > 180.0:
        return None
    return value


def normalize_delivery_type(raw: Any) -> Optional[str]:
    if raw is None:
        return None
    text = str(raw).strip().casefold()
    return text or None


def location_scoring_applicable(delivery_type: Any) -> bool:
    """True for in_person and hybrid (in-person component)."""
    normalized = normalize_delivery_type(delivery_type)
    return normalized in _LOCATION_APPLICABLE_DELIVERY


def haversine_distance_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    *,
    earth_radius_km: float = EARTH_RADIUS_KM,
) -> float:
    """Straight-line geographical distance in kilometres."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dlon / 2.0) ** 2
    )
    # Clamp for floating-point safety near antipodes / identical points.
    a = min(1.0, max(0.0, a))
    return float(earth_radius_km) * 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _provider_id_of(candidate: Mapping[str, Any]) -> str:
    return str(candidate.get("provider_id") or "").strip()


def _provider_coordinates(
    candidate: Mapping[str, Any],
) -> tuple[Optional[float], Optional[float], Optional[str]]:
    """
    Return (lat, lon, error_status).

    error_status is set when coordinates are present but invalid; missing
    coordinates return (None, None, None) so the caller can mark missing.
    """
    raw_lat = candidate.get("latitude")
    raw_lon = candidate.get("longitude")
    if raw_lat is None and raw_lon is None:
        return None, None, None

    lat = validate_latitude(parse_coordinate(raw_lat))
    lon = validate_longitude(parse_coordinate(raw_lon))
    if lat is None or lon is None:
        return None, None, STATUS_INVALID_COORDINATES
    return lat, lon, None


def score_eligible_provider_locations(
    *,
    candidates: Sequence[Mapping[str, Any]] | None,
    customer_latitude: Any,
    customer_longitude: Any,
    delivery_type: Any,
) -> Dict[str, LocationScoreResult]:
    """
    Score every eligible candidate relative to the full pool.

    ``d_max`` is the maximum finite distance among candidates with valid
    coordinates. Providers without usable coordinates receive null scores
    without affecting d_max.
    """
    pool = [c for c in (candidates or []) if isinstance(c, Mapping)]
    results: Dict[str, LocationScoreResult] = {}

    if not location_scoring_applicable(delivery_type):
        for candidate in pool:
            provider_id = _provider_id_of(candidate)
            if not provider_id:
                continue
            results[provider_id] = LocationScoreResult(
                provider_id=provider_id,
                location_score=None,
                distance_km=None,
                scoring_status=STATUS_NOT_APPLICABLE,
            )
        return results

    cust_lat_parsed = parse_coordinate(customer_latitude)
    cust_lon_parsed = parse_coordinate(customer_longitude)
    cust_lat = validate_latitude(cust_lat_parsed)
    cust_lon = validate_longitude(cust_lon_parsed)
    if cust_lat is None or cust_lon is None:
        if customer_latitude is None or customer_longitude is None:
            status = STATUS_MISSING_CUSTOMER_COORDINATES
        else:
            status = STATUS_INVALID_COORDINATES
        for candidate in pool:
            provider_id = _provider_id_of(candidate)
            if not provider_id:
                continue
            results[provider_id] = LocationScoreResult(
                provider_id=provider_id,
                location_score=None,
                distance_km=None,
                scoring_status=status,
            )
        return results

    distances: Dict[str, float] = {}
    pending: Dict[str, LocationScoreResult] = {}

    for candidate in pool:
        provider_id = _provider_id_of(candidate)
        if not provider_id:
            continue

        lat, lon, invalid_status = _provider_coordinates(candidate)
        if invalid_status:
            pending[provider_id] = LocationScoreResult(
                provider_id=provider_id,
                location_score=None,
                distance_km=None,
                scoring_status=invalid_status,
            )
            continue
        if lat is None or lon is None:
            pending[provider_id] = LocationScoreResult(
                provider_id=provider_id,
                location_score=None,
                distance_km=None,
                scoring_status=STATUS_MISSING_PROVIDER_COORDINATES,
            )
            continue

        distance = haversine_distance_km(cust_lat, cust_lon, lat, lon)
        # Guard tiny floating noise so identical points compare cleanly.
        if distance < 0:
            distance = 0.0
        distances[provider_id] = distance

    if not distances:
        return pending

    d_max = max(distances.values())
    all_equal = all(
        math.isclose(distance, d_max, abs_tol=1e-9) for distance in distances.values()
    )

    for provider_id, distance in distances.items():
        if len(distances) == 1 or all_equal or d_max <= 0.0:
            score = 100.0
        else:
            score = _clamp_score(100.0 * (1.0 - (distance / d_max)))

        results[provider_id] = LocationScoreResult(
            provider_id=provider_id,
            location_score=score,
            distance_km=round(distance, 4),
            scoring_status=STATUS_CALCULATED,
        )

    results.update(pending)
    return results

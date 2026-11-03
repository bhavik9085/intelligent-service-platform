"""
Configurable experience benchmarks.

Benchmarks define the diminishing-returns scale for normalizing years of
experience.

Resolution policy:
  1. Skill-specific benchmark only when explicitly configured for the
     (service_type, skill) pair.
  2. Otherwise the service-type level benchmark for that service.
  3. Otherwise DEFAULT_EXPERIENCE_BENCHMARK (10 years).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional, Tuple, Union

# service_type slug -> skill_name -> benchmark years (explicit overrides only)
ServiceSkillBenchmarks = Dict[str, Dict[str, float]]

# service_type slug -> benchmark years (primary configuration level)
ServiceTypeBenchmarks = Dict[str, float]

# Backwards-compatible alias used by earlier call sites.
ServiceDefaultBenchmarks = ServiceTypeBenchmarks

# Used when no service-type or skill-specific benchmark is configured.
DEFAULT_EXPERIENCE_BENCHMARK = 10.0

# Populate for deployed services. Empty entries fall back to the default above.
SERVICE_TYPE_BENCHMARKS: ServiceTypeBenchmarks = {}
SERVICE_SKILL_BENCHMARKS: ServiceSkillBenchmarks = {}

# Legacy name kept as an alias of the service-type registry.
SERVICE_DEFAULT_BENCHMARKS = SERVICE_TYPE_BENCHMARKS


@dataclass(frozen=True)
class BenchmarkResolution:
    """Result of resolving a benchmark for one requested skill."""

    years: Optional[float]
    source: Optional[str]  # skill_specific | service_type | default | None
    configured: bool

    @property
    def missing(self) -> bool:
        return not self.configured


def _as_positive_years(value: Any) -> Optional[float]:
    try:
        years = float(value)
    except (TypeError, ValueError):
        return None
    if years <= 0:
        return None
    return years


def _match_skill_years(
    mapping: Mapping[str, Any] | None, skill_key: str
) -> Optional[float]:
    if not isinstance(mapping, Mapping) or not skill_key:
        return None
    found = _as_positive_years(mapping.get(skill_key))
    if found is not None:
        return found
    for key, value in mapping.items():
        if str(key).casefold() == skill_key.casefold():
            return _as_positive_years(value)
    return None


def split_benchmark_config(
    raw: Optional[Mapping[str, Any]],
) -> Tuple[Optional[ServiceSkillBenchmarks], Optional[ServiceTypeBenchmarks]]:
    """
    Accept flexible override payloads from callers/tests:

    - {"service_types": {...}, "skills": {...}}
    - {service_slug: years}              → service-type map
    - {service_slug: {skill: years}}     → skill-specific map
    """
    if not isinstance(raw, Mapping) or not raw:
        return None, None

    if "service_types" in raw or "skills" in raw:
        skills_raw = raw.get("skills")
        services_raw = raw.get("service_types")
        skills = skills_raw if isinstance(skills_raw, Mapping) else None
        services = services_raw if isinstance(services_raw, Mapping) else None
        return skills, services  # type: ignore[return-value]

    values = list(raw.values())
    if values and all(isinstance(value, Mapping) for value in values):
        return raw, None  # type: ignore[return-value]
    if values and all(
        isinstance(value, (int, float)) and not isinstance(value, bool)
        for value in values
    ):
        return None, raw  # type: ignore[return-value]

    # Mixed / unknown shape: treat nested maps as skill-specific only.
    skills: Dict[str, Dict[str, float]] = {}
    services: Dict[str, float] = {}
    for key, value in raw.items():
        if isinstance(value, Mapping):
            skills[str(key)] = dict(value)  # type: ignore[arg-type]
        else:
            parsed = _as_positive_years(value)
            if parsed is not None:
                services[str(key)] = parsed
    return (skills or None), (services or None)


def resolve_experience_benchmark(
    *,
    service_type: str,
    skill: str,
    experience_requirement: Optional[Mapping[str, Any]] = None,
    skill_benchmarks: Optional[ServiceSkillBenchmarks] = None,
    service_type_benchmarks: Optional[ServiceTypeBenchmarks] = None,
    # Legacy keyword aliases
    benchmarks: Optional[Union[ServiceSkillBenchmarks, Mapping[str, float]]] = None,
    service_defaults: Optional[ServiceTypeBenchmarks] = None,
) -> BenchmarkResolution:
    """
    Resolve the benchmark years for one (service_type, skill) pair.

    Lookup order:
      1. Explicit skill-specific override (argument / requirement / module)
      2. Service-type level (argument / requirement.benchmark_years / module)
      3. DEFAULT_EXPERIENCE_BENCHMARK (10)
    """
    skill_key = str(skill or "").strip()
    service_key = str(service_type or "").strip()
    if not skill_key or not service_key:
        return BenchmarkResolution(
            years=DEFAULT_EXPERIENCE_BENCHMARK,
            source="default",
            configured=True,
        )

    # Normalize legacy `benchmarks` argument into skill vs service maps.
    legacy_skills, legacy_services = split_benchmark_config(
        benchmarks if isinstance(benchmarks, Mapping) else None
    )
    if skill_benchmarks is None:
        skill_benchmarks = legacy_skills
    if service_type_benchmarks is None:
        service_type_benchmarks = (
            service_defaults if service_defaults is not None else legacy_services
        )

    requirement = (
        experience_requirement if isinstance(experience_requirement, Mapping) else {}
    )

    # 1) Explicit skill-specific configuration
    for mapping in (
        (skill_benchmarks or {}).get(service_key),
        (requirement.get("skill_benchmarks")
         if isinstance(requirement.get("skill_benchmarks"), Mapping)
         else None),
        SERVICE_SKILL_BENCHMARKS.get(service_key),
    ):
        found = _match_skill_years(mapping, skill_key)
        if found is not None:
            return BenchmarkResolution(
                years=found, source="skill_specific", configured=True
            )

    # 2) Service-type level configuration
    for mapping in (
        service_type_benchmarks,
        SERVICE_TYPE_BENCHMARKS,
    ):
        if isinstance(mapping, Mapping):
            found = _as_positive_years(mapping.get(service_key))
            if found is not None:
                return BenchmarkResolution(
                    years=found, source="service_type", configured=True
                )

    for field in ("benchmark_years", "benchmark"):
        found = _as_positive_years(requirement.get(field))
        if found is not None:
            return BenchmarkResolution(
                years=found, source="service_type", configured=True
            )

    return BenchmarkResolution(
        years=DEFAULT_EXPERIENCE_BENCHMARK,
        source="default",
        configured=True,
    )

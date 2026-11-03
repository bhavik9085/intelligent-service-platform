"""
Factor-level suitability scorers used by the matching pipeline.

Each module computes one suitability factor independently. Aggregation and
weighting happen in later pipeline stages.
"""

from Algorithm.matching_scores.availability_score import (
    AvailabilityScoreResult,
    load_availability_inputs,
    score_provider_availability,
    score_providers_availability,
)
from Algorithm.matching_scores.budget_score import (
    BudgetScoreResult,
    score_price_compatibility,
    score_provider_budget,
    score_value_for_money,
)
from Algorithm.matching_scores.common_parameter_score import (
    CommonParameterScoreResult,
    resolve_common_scorer_parameter_keys,
    score_provider_common_parameters,
    score_review_based_parameter,
)
from Algorithm.matching_scores.final_matching_score import (
    FinalMatchingScoreResult,
    attach_final_matching_scores,
    calculate_final_matching_score,
    extract_parameter_score,
)
from Algorithm.matching_scores.ranking_explanation import (
    ProviderRankingExplanation,
    build_job_matching_priorities,
    rank_and_explain_providers,
)
from Algorithm.matching_scores.experience_benchmarks import (
    BenchmarkResolution,
    resolve_experience_benchmark,
)
from Algorithm.matching_scores.experience_score import (
    ExperienceBreakdownItem,
    ExperienceScoreResult,
    score_provider_experience,
)
from Algorithm.matching_scores.location_score import (
    LocationScoreResult,
    haversine_distance_km,
    score_eligible_provider_locations,
)
from Algorithm.matching_scores.reputation_score import (
    AspectScoreDetail,
    ParameterReputationScore,
    ProviderReputationResult,
    score_parameter_reputation,
    score_provider_reputation,
    score_review_aspect,
)
from Algorithm.matching_scores.skill_score import (
    ProviderSkillScores,
    SkillMatchBreakdownItem,
    SkillScoreResult,
    score_preferred_skills,
    score_provider_skills,
    score_required_skills,
    score_skills,
)

__all__ = [
    "AspectScoreDetail",
    "AvailabilityScoreResult",
    "BenchmarkResolution",
    "BudgetScoreResult",
    "CommonParameterScoreResult",
    "ExperienceBreakdownItem",
    "ExperienceScoreResult",
    "FinalMatchingScoreResult",
    "LocationScoreResult",
    "ParameterReputationScore",
    "ProviderRankingExplanation",
    "ProviderReputationResult",
    "ProviderSkillScores",
    "SkillMatchBreakdownItem",
    "SkillScoreResult",
    "attach_final_matching_scores",
    "calculate_final_matching_score",
    "extract_parameter_score",
    "haversine_distance_km",
    "load_availability_inputs",
    "build_job_matching_priorities",
    "rank_and_explain_providers",
    "resolve_common_scorer_parameter_keys",
    "resolve_experience_benchmark",
    "score_eligible_provider_locations",
    "score_parameter_reputation",
    "score_preferred_skills",
    "score_price_compatibility",
    "score_provider_availability",
    "score_provider_budget",
    "score_provider_common_parameters",
    "score_provider_experience",
    "score_provider_reputation",
    "score_provider_skills",
    "score_providers_availability",
    "score_required_skills",
    "score_review_aspect",
    "score_review_based_parameter",
    "score_skills",
    "score_value_for_money",
]

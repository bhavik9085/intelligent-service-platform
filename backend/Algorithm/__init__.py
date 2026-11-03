"""
Provider matching and recommendation pipeline stages.

Each pipeline stage lives in its own module. Weighting, score aggregation,
ranking, and explanation are the remaining stages.
"""

from Algorithm.exceptions import (
    MatchingError,
    RequestNotFoundError,
    UnknownServiceTypeError,
)
from Algorithm.step1_candidate_retrieval import (
    CandidateProvider,
    CandidateRetrievalResult,
    retrieve_provider_candidates,
)
from Algorithm.step2_eligibility import EligibilityResult, evaluate_provider_eligibility
from Algorithm.step3_suitability import SuitabilityResult, evaluate_provider_suitability

__all__ = [
    "MatchingError",
    "RequestNotFoundError",
    "UnknownServiceTypeError",
    "CandidateProvider",
    "CandidateRetrievalResult",
    "retrieve_provider_candidates",
    "EligibilityResult",
    "evaluate_provider_eligibility",
    "SuitabilityResult",
    "evaluate_provider_suitability",
]

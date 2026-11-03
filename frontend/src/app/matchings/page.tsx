"use client";

import { createLayout, stagger } from "animejs";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Suspense,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import {
  customerAuthHeaders,
  loadCustomerSession,
  type CustomerSession,
} from "@/lib/customerSession";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type LayoutMode = "vertical" | "horizontal";

type DraftChatMessage = { role: string; text: string };

function loadDraftChatHistory(userId: string): DraftChatMessage[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(`tandem.request.draft.${userId}`);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as { chatHistory?: DraftChatMessage[] };
    if (!Array.isArray(parsed?.chatHistory)) return [];
    return parsed.chatHistory
      .filter((item) => item && typeof item === "object")
      .map((item) => ({
        role: String(item.role || "user"),
        text: String(item.text || ""),
      }));
  } catch {
    return [];
  }
}

type SkillScoreBreakdownItem = {
  skill: string;
  relevance_score: number;
  matched: boolean;
  contribution: number;
};

type SkillScoreDetails = {
  applicable: boolean;
  score: number | null;
  breakdown: SkillScoreBreakdownItem[];
};

type ReputationAspectDetail = {
  score?: number | null;
  evidence_count?: number;
  distinct_review_count?: number;
};

type ReputationParameterScore = {
  parameter_key?: string;
  score?: number | null;
  reputation_score?: number | null;
  coverage?: number;
  distinct_review_count?: number;
  direction?: string;
  target?: number | null;
  mapped_aspect_count?: number;
  scored_aspect_count?: number;
  weight?: number;
  weight_share?: number;
  aspects?: Record<string, ReputationAspectDetail>;
};

type CandidateProvider = {
  provider_id: string;
  full_name?: string | null;
  bio?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  service_radius_km?: number | null;
  distance_km?: number | null;
  location_score?: number | null;
  location_scoring_status?: string | null;
  availability_score?: number | null;
  availability_scoring_status?: string | null;
  availability_score_breakdown?: {
    provider_id?: string;
    availability_score?: number | null;
    scoring_status?: string | null;
    timezone?: string | null;
    has_weekly_availability?: boolean;
    blocking_unavailability_count?: number;
    blocking_booking_count?: number;
  };
  service_delivery_preference?: string | null;
  preferred_budget_levels?: string[] | null;
  is_active: boolean;
  capabilities: Array<{
    skill_name?: string | null;
    years_experience?: number | null;
    experience_description?: string | null;
    service_type?: string | null;
  }>;
  skills: Array<{
    skill_name?: string | null;
    years_experience?: number | null;
  }>;
  experience: Array<{
    service_type?: string | null;
    experience_description?: string | null;
    skills?: Array<{ skill_name?: string | null; years_experience?: number | null }>;
  }>;
  required_skills_score?: number | null;
  preferred_skills_score?: number | null;
  skill_score_breakdown?: {
    required_skills?: SkillScoreDetails;
    preferred_skills?: SkillScoreDetails;
  };
  experience_score?: number | null;
  experience_coverage?: number | null;
  experience_score_breakdown?: {
    applicable?: boolean;
    status?: string;
    configuration_error?: string | null;
    experience_score?: number | null;
    experience_coverage?: number;
    direction?: string;
    debug_input?: Record<string, unknown>;
    breakdown?: Array<{
      skill_key?: string;
      skill?: string;
      relevance?: number;
      relevance_score?: number;
      years_experience?: number | null;
      years?: number | string | null;
      benchmark_used?: number | null;
      benchmark_years?: number | null;
      calculated_score?: number | null;
      score?: number | null;
      data_status?: string;
      evidence_status?: string;
      benchmark_source?: string | null;
      direction?: string | null;
    }>;
  };
  reputation_score?: number | null;
  reputation_raw_score?: number | null;
  reputation_coverage?: number | null;
  reputation_direction?: string | null;
  reputation_distinct_review_count?: number | null;
  provider_reputation_score?: number | null;
  provider_reputation_coverage?: number | null;
  reputation_parameter_scores?: Record<string, ReputationParameterScore>;
  reputation_score_breakdown?: {
    provider_id?: string;
    parameter_scores?: Record<string, ReputationParameterScore>;
  };
  value_for_money_score?: number | null;
  value_for_money_status?: string | null;
  price_compatibility_score?: number | null;
  price_compatibility_status?: string | null;
  preferred_budget_levels?: string[] | null;
  budget_score_breakdown?: {
    provider_id?: string;
    value_for_money_score?: number | null;
    value_for_money_status?: string | null;
    value_for_money_evidence_count?: number;
    value_for_money_distinct_review_count?: number;
    price_compatibility_score?: number | null;
    price_compatibility_status?: string | null;
    customer_budget_level?: string | null;
    preferred_budget_levels?: string[];
  };
  common_parameter_scores?: Record<
    string,
    {
      parameter_key?: string;
      provider_id?: string;
      score?: number | null;
      coverage?: number;
      distinct_review_count?: number;
      direction?: string;
      reputation_score?: number | null;
      mapped_aspect_count?: number;
      scored_aspect_count?: number;
      weight?: number;
      aspects?: Record<string, ReputationAspectDetail>;
    }
  >;
  common_parameter_score_breakdown?: Record<
    string,
    {
      parameter_key?: string;
      score?: number | null;
      coverage?: number;
      distinct_review_count?: number;
      direction?: string;
      weight?: number;
      aspects?: Record<string, ReputationAspectDetail>;
    }
  >;
  final_score?: number | null;
  matching_confidence?: number | null;
  evidence_coverage?: number | null;
  final_score_status?: string | null;
  final_score_breakdown?: {
    provider_id?: string;
    final_score?: number | null;
    confidence?: number | null;
    status?: string;
    applicable_weight_total?: number;
    valid_weight_total?: number;
    missing_weight_total?: number;
    contributions?: Array<{
      parameter_key?: string;
      weight?: number;
      score?: number | null;
      score_status?: string;
      effective_score?: number;
      weighted_contribution?: number;
    }>;
  };
  rank?: number | null;
  matching_summary?: string | null;
  ranking_reason?: string | null;
  parameter_breakdown?: Array<{
    parameter_key?: string;
    parameter_name?: string;
    score?: number | null;
    weight?: number;
    weighted_contribution?: number;
    score_reduction?: number;
    scoring_status?: string;
  }>;
  strongest_contributions?: Array<{
    parameter_key?: string;
    parameter_name?: string;
    score?: number | null;
    weight?: number;
    weighted_contribution?: number;
    score_reduction?: number;
    scoring_status?: string;
    kind?: string;
  }>;
  largest_reductions?: Array<{
    parameter_key?: string;
    parameter_name?: string;
    score?: number | null;
    weight?: number;
    weighted_contribution?: number;
    score_reduction?: number;
    scoring_status?: string;
    kind?: string;
  }>;
  key_strengths?: Array<{
    parameter_key?: string;
    parameter_name?: string;
    score?: number | null;
    weight?: number;
    weighted_contribution?: number;
    kind?: string;
  }>;
  key_weaknesses?: Array<{
    parameter_key?: string;
    parameter_name?: string;
    score?: number | null;
    weight?: number;
    weighted_contribution?: number;
    kind?: string;
  }>;
  missing_evidence?: Array<{
    parameter_key?: string;
    parameter_name?: string;
    score?: number | null;
    weight?: number;
    weighted_contribution?: number;
    kind?: string;
  }>;
  ranking_explanation?: {
    provider_id?: string;
    final_score?: number | null;
    evidence_coverage?: number | null;
    confidence?: number | null;
    rank?: number;
    summary?: string;
    ranking_reason?: string;
  };
};

type EligibilityBucketItem = {
  provider: CandidateProvider;
  reasons: string[];
  unknown_reasons?: string[];
};

type MatchingResult = {
  service_request_id: string;
  stage: string;
  completed_stages: string[];
  pending_stages: string[];
  service_type: string;
  delivery_type?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  required_skills: Array<{
    skill: string;
    relevance_score: number;
    reason?: string;
  }>;
  preferred_skills: Array<{
    skill: string;
    relevance_score: number;
    reason?: string;
  }>;
  applied_constraints?: string[];
  soft_steps_applied?: string[];
  skills_considered?: string[];
  hard_excluded_count?: number;
  candidate_count: number;
  candidates: CandidateProvider[];
  excluded_count?: number;
  excluded_candidates?: EligibilityBucketItem[];
  unknown_count?: number;
  unknown_candidates?: EligibilityBucketItem[];
  weight_generation_status?: string | null;
  weight_generation_error?: string | null;
  weight_source?: string | null;
  parameter_weights?: Array<{
    parameter_key: string;
    weight: number;
    reason?: string;
  }>;
  job_matching_priorities?: Array<{
    parameter_key: string;
    parameter_name?: string;
    weight: number;
    reason?: string | null;
  }>;
  suitability_factors_evaluated?: string[];
};

function formatSkillScore(score: number | null | undefined, applicable?: boolean): string {
  if (applicable === false || score == null) return "N/A";
  return `${Number(score).toFixed(1)}`;
}

function formatReputationScore(score: number | null | undefined): string {
  if (score == null) return "no reviews";
  return Number(score).toFixed(1);
}

function formatBudgetScore(
  score: number | null | undefined,
  status?: string | null
): string {
  if (score != null) return Number(score).toFixed(1);
  if (status === "no_evidence") return "no evidence";
  if (status === "missing_customer_budget") return "no customer budget";
  if (status === "missing_provider_preference") return "no provider preference";
  if (status) return status.replaceAll("_", " ");
  return "n/a";
}

function formatBudgetLevelsLabel(values: string[] | null | undefined): string {
  const levels = (values || [])
    .map((value) => String(value || "").trim().toLowerCase())
    .filter(Boolean);
  if (!levels.length) return "—";
  if (
    levels.includes("low") &&
    levels.includes("medium") &&
    levels.includes("high") &&
    levels.length === 3
  ) {
    return "All";
  }
  return levels.map((level) => level[0].toUpperCase() + level.slice(1)).join(", ");
}

function reputationParameterEntries(
  candidate: CandidateProvider
): Array<[string, ReputationParameterScore]> {
  const scores =
    candidate.reputation_parameter_scores ||
    candidate.reputation_score_breakdown?.parameter_scores ||
    {};
  return Object.entries(scores);
}

function commonParameterEntries(
  candidate: CandidateProvider
): Array<
  [
    string,
    NonNullable<CandidateProvider["common_parameter_scores"]>[string],
  ]
> {
  const scores =
    candidate.common_parameter_scores ||
    candidate.common_parameter_score_breakdown ||
    {};
  return Object.entries(scores);
}

function skillLabels(
  skills: MatchingResult["required_skills"] | undefined
): string {
  if (!skills?.length) return "—";
  return skills
    .map((item) =>
      typeof item === "string"
        ? item
        : `${item.skill}${item.relevance_score != null ? ` (${item.relevance_score})` : ""}`
    )
    .join(", ");
}

function jobPriorityRows(result: MatchingResult): Array<{
  parameter_key: string;
  parameter_name?: string;
  weight: number;
  reason?: string | null;
}> {
  if (result.job_matching_priorities?.length) {
    return result.job_matching_priorities;
  }
  return [...(result.parameter_weights || [])]
    .filter((item) => Number(item.weight) > 0)
    .sort((a, b) => Number(b.weight) - Number(a.weight))
    .map((item) => ({
      parameter_key: item.parameter_key,
      parameter_name: item.parameter_key.replaceAll("_", " "),
      weight: item.weight,
      reason: item.reason ?? null,
    }));
}

type AnimeLayout = ReturnType<typeof createLayout>;

type PublicProviderProfile = {
  id: string;
  full_name: string;
  bio?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  service_radius_km?: number | null;
  service_delivery_preference?: string | null;
  preferred_budget_levels?: string[] | null;
  experience_data?: Array<{
    category?: string | null;
    subcategory?: string | null;
    service_type?: string | null;
    experience_description?: string | null;
    skills?: Array<{
      skill_name?: string | null;
      years_experience?: number | null;
    }>;
  }> | null;
  availability?: Array<{
    day_of_week: number;
    start_time: string;
    end_time: string;
    is_available: boolean;
    timezone: string;
  }> | null;
  is_active: boolean;
  presence?: {
    status: "available" | "busy" | "unavailable";
    reason?: string | null;
    booking_id?: string | null;
  } | null;
  average_rating?: number | null;
  total_reviews?: number;
  recent_reviews?: Array<{
    id: string;
    rating: number;
    review_text?: string | null;
    created_at?: string | null;
  }>;
};

const WEEK_DAY_LABELS = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];

const TOP_MATCH_COUNT = 5;

function CandidateCard({
  candidate,
  badge,
  badgeClassName,
  reasons,
  onSelect,
}: {
  candidate: CandidateProvider;
  badge?: string;
  badgeClassName?: string;
  reasons?: string[];
  onSelect?: (candidate: CandidateProvider) => void;
}) {
  const [showBreakdown, setShowBreakdown] = useState(false);
  const experienceText = candidate.experience[0]?.experience_description?.trim();
  const bioText = candidate.bio?.trim();
  const showExperience =
    Boolean(experienceText) && experienceText !== bioText;

  const evidenceCoverage =
    candidate.evidence_coverage ?? candidate.matching_confidence;
  const strongest =
    candidate.strongest_contributions || candidate.key_strengths || [];
  const reductions = candidate.largest_reductions || [];
  const breakdown = candidate.parameter_breakdown || [];
  const hasMatchingResult =
    candidate.final_score != null ||
    evidenceCoverage != null ||
    candidate.rank != null ||
    Boolean(candidate.ranking_reason) ||
    breakdown.length > 0;
  const clickable = typeof onSelect === "function";

  return (
    <article
      data-provider-id={candidate.provider_id}
      role={clickable ? "button" : undefined}
      tabIndex={clickable ? 0 : undefined}
      onClick={clickable ? () => onSelect(candidate) : undefined}
      onKeyDown={
        clickable
          ? (event) => {
              if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                onSelect(candidate);
              }
            }
          : undefined
      }
      className={`candidate-card flex h-full min-w-0 flex-col rounded-[24px] border border-slate-200/60 bg-white px-7 py-6 shadow-sm transition ${
        clickable
          ? "cursor-pointer hover:border-[#0064b9]/40 hover:shadow-md focus:outline-none focus-visible:ring-2 focus-visible:ring-[#0064b9]/40"
          : ""
      }`}
    >
      <div className="mb-3 flex flex-wrap items-start justify-between gap-3">
        <h2 className="font-heading text-[20px] font-bold text-slate-900">
          {candidate.full_name || "Provider"}
        </h2>
        {badge ? (
          <span
            className={`rounded-full px-3 py-1 text-[12px] font-semibold ${badgeClassName || "bg-slate-100 text-slate-700"}`}
          >
            {badge}
          </span>
        ) : null}
      </div>

      {bioText && (
        <p className="mb-3 text-[14px] leading-relaxed text-slate-600">{bioText}</p>
      )}

      <div className="mb-3 text-[13px] text-slate-500">
        Delivery: {candidate.service_delivery_preference || "—"}
        {candidate.service_radius_km != null
          ? ` · Radius ${candidate.service_radius_km} km`
          : ""}
        {candidate.distance_km != null
          ? ` · Distance ${Number(candidate.distance_km).toFixed(1)} km`
          : ""}
      </div>

      <div className="mb-3">
        <div className="mb-1.5 text-[10px] font-bold tracking-widest text-slate-500">
          SKILLS FOR THIS SERVICE
        </div>
        <div className="flex flex-wrap gap-1.5">
          {candidate.skills.length > 0 ? (
            candidate.skills.map((skill, skillIndex) => (
              <span
                key={`${candidate.provider_id}-${skill.skill_name}-${skillIndex}`}
                className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] text-slate-600"
              >
                {skill.skill_name}
                {skill.years_experience != null
                  ? ` · ${skill.years_experience}y`
                  : ""}
              </span>
            ))
          ) : (
            <span className="text-[11px] text-slate-400">No skills listed</span>
          )}
        </div>
      </div>

      {hasMatchingResult && (
        <div className="mb-3 flex flex-wrap gap-2 text-[13px]">
          {candidate.rank != null && (
            <span className="rounded-full bg-emerald-600 px-3 py-1 font-semibold text-white">
              Rank #{candidate.rank}
            </span>
          )}
          <span className="rounded-full bg-slate-100 px-3 py-1 font-semibold text-slate-800">
            Score{" "}
            {candidate.final_score == null
              ? "N/A"
              : Number(candidate.final_score).toFixed(1)}
          </span>
          <span className="rounded-full bg-slate-100 px-3 py-1 font-semibold text-slate-800">
            Evidence coverage{" "}
            {evidenceCoverage == null
              ? "N/A"
              : `${Number(evidenceCoverage).toFixed(0)}%`}
          </span>
        </div>
      )}

      {reasons && reasons.length > 0 && (
        <ul className="mb-4 list-disc space-y-1 pl-5 text-[13px] leading-relaxed text-slate-600">
          {reasons.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      )}

      {hasMatchingResult && (
        <div className="mb-4 space-y-3 rounded-2xl border border-emerald-100 bg-emerald-50/50 px-4 py-3">
          {(candidate.ranking_reason ||
            candidate.ranking_explanation?.ranking_reason) && (
            <div>
              <div className="mb-1 text-[11px] font-bold tracking-widest text-emerald-800">
                RANKING EXPLANATION
              </div>
              <p className="text-[12px] leading-relaxed text-slate-700">
                {candidate.ranking_reason ||
                  candidate.ranking_explanation?.ranking_reason}
              </p>
            </div>
          )}

          {(strongest.length > 0 || reductions.length > 0) && (
            <div>
              <div className="mb-2 text-[11px] font-bold tracking-widest text-emerald-800">
                WHAT INFLUENCED THIS RESULT
              </div>
              <div className="space-y-2 text-[12px]">
                <div className="rounded-xl bg-white px-3 py-2">
                  <div className="mb-2 font-semibold text-emerald-800">
                    Strongest contributions
                  </div>
                  {strongest.length ? (
                    <div className="flex flex-wrap gap-2">
                      {strongest.map((item) => (
                        <span
                          key={`${candidate.provider_id}-pos-${item.parameter_key}`}
                          className="rounded-full bg-emerald-50 px-3 py-1 font-medium text-emerald-900"
                        >
                          {item.parameter_name || item.parameter_key}
                          {item.weighted_contribution != null
                            ? ` · +${Number(item.weighted_contribution).toFixed(1)} pts`
                            : ""}
                          {item.score != null
                            ? ` (score ${Number(item.score).toFixed(0)})`
                            : ""}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <p className="text-slate-500">None</p>
                  )}
                </div>
                <div className="rounded-xl bg-white px-3 py-2">
                  <div className="mb-2 font-semibold text-rose-800">
                    Largest score reductions
                  </div>
                  {reductions.length ? (
                    <div className="flex flex-wrap gap-2">
                      {reductions.map((item) => (
                        <span
                          key={`${candidate.provider_id}-red-${item.parameter_key}`}
                          className="rounded-full bg-rose-50 px-3 py-1 font-medium text-rose-900"
                        >
                          {item.parameter_name || item.parameter_key}
                          {item.score_reduction != null
                            ? ` · −${Number(item.score_reduction).toFixed(1)} pts`
                            : ""}
                          {item.scoring_status === "missing_evidence" ||
                          item.kind === "missing_evidence"
                            ? " (missing evidence)"
                            : item.score != null
                              ? ` (score ${Number(item.score).toFixed(0)})`
                              : ""}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <p className="text-slate-500">None</p>
                  )}
                </div>
              </div>
            </div>
          )}

          {breakdown.length > 0 && (
            <div>
              <button
                type="button"
                onClick={(event) => {
                  event.stopPropagation();
                  setShowBreakdown((open) => !open);
                }}
                className="text-[12px] font-semibold text-[#0064b9] hover:underline"
              >
                {showBreakdown
                  ? "Hide detailed score breakdown"
                  : "Show detailed score breakdown"}
              </button>
              {showBreakdown && (
                <ul className="mt-2 space-y-1 text-[12px] text-slate-700">
                  {breakdown.map((item) => (
                    <li
                      key={`${candidate.provider_id}-bd-${item.parameter_key}`}
                      className="flex flex-wrap items-baseline gap-x-2"
                    >
                      <span className="font-medium">
                        {item.parameter_name || item.parameter_key}
                      </span>
                      <span className="text-slate-500">
                        w=
                        {item.weight != null
                          ? `${Number(item.weight).toFixed(1)}%`
                          : "—"}
                      </span>
                      <span
                        className={
                          item.scoring_status === "missing_evidence"
                            ? "font-semibold text-amber-700"
                            : item.score === 0
                              ? "font-semibold text-slate-700"
                              : "font-semibold text-emerald-800"
                        }
                      >
                        {item.scoring_status === "missing_evidence"
                          ? "missing evidence"
                          : item.score == null
                            ? "n/a"
                            : `score ${Number(item.score).toFixed(1)}`}
                      </span>
                      <span className="text-slate-500">
                        +
                        {item.weighted_contribution == null
                          ? "—"
                          : Number(item.weighted_contribution).toFixed(1)}
                      </span>
                      <span className="text-slate-500">
                        −
                        {item.score_reduction == null
                          ? "—"
                          : Number(item.score_reduction).toFixed(1)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>
      )}

      {(candidate.location_score != null ||
        candidate.location_scoring_status ||
        candidate.distance_km != null) && (
        <div className="mt-4 rounded-2xl border border-sky-100 bg-sky-50/60 px-4 py-3">
          <div className="mb-2 text-[12px] font-bold tracking-widest text-sky-800">
            LOCATION SCORE
          </div>
          <div className="flex flex-wrap gap-2 text-[13px]">
            <span className="rounded-full bg-white px-3 py-1 font-semibold text-slate-800">
              Score:{" "}
              {candidate.location_score == null
                ? "N/A"
                : Number(candidate.location_score).toFixed(1)}
            </span>
            <span className="rounded-full bg-white px-3 py-1 font-semibold text-slate-800">
              Distance:{" "}
              {candidate.distance_km == null
                ? "—"
                : `${Number(candidate.distance_km).toFixed(2)} km`}
            </span>
            {candidate.location_scoring_status && (
              <span className="rounded-full bg-white px-3 py-1 font-semibold text-slate-600">
                {candidate.location_scoring_status}
              </span>
            )}
          </div>
        </div>
      )}

      {(candidate.availability_score != null ||
        candidate.availability_scoring_status ||
        candidate.availability_score_breakdown) && (
        <div className="mt-4 rounded-2xl border border-violet-100 bg-violet-50/60 px-4 py-3">
          <div className="mb-2 text-[12px] font-bold tracking-widest text-violet-800">
            AVAILABILITY SCORE
          </div>
          <div className="mb-3 flex flex-wrap gap-2 text-[13px]">
            <span className="rounded-full bg-white px-3 py-1 font-semibold text-slate-800">
              Score:{" "}
              {(candidate.availability_score ??
                candidate.availability_score_breakdown?.availability_score) ==
              null
                ? "N/A"
                : Number(
                    candidate.availability_score ??
                      candidate.availability_score_breakdown?.availability_score
                  ).toFixed(0)}
            </span>
            {(candidate.availability_scoring_status ||
              candidate.availability_score_breakdown?.scoring_status) && (
              <span className="rounded-full bg-white px-3 py-1 font-semibold text-slate-600">
                {candidate.availability_scoring_status ||
                  candidate.availability_score_breakdown?.scoring_status}
              </span>
            )}
            {candidate.availability_score_breakdown?.timezone && (
              <span className="rounded-full bg-white px-3 py-1 font-semibold text-slate-600">
                TZ: {candidate.availability_score_breakdown.timezone}
              </span>
            )}
          </div>
          <div className="flex flex-wrap gap-2 text-[12px] text-slate-600">
            <span className="rounded-full bg-white px-3 py-1">
              Weekly schedule:{" "}
              {candidate.availability_score_breakdown?.has_weekly_availability
                ? "yes"
                : "no"}
            </span>
            <span className="rounded-full bg-white px-3 py-1">
              Blocking unavailability:{" "}
              {candidate.availability_score_breakdown
                ?.blocking_unavailability_count ?? 0}
            </span>
            <span className="rounded-full bg-white px-3 py-1">
              Blocking bookings:{" "}
              {candidate.availability_score_breakdown
                ?.blocking_booking_count ?? 0}
            </span>
          </div>
          <p className="mt-3 text-[12px] leading-relaxed text-violet-900/80">
            100 means at least one free start time exists in the customer&apos;s
            requested window after weekly hours, unavailability, and active
            bookings. 0 means none. N/A means timing or schedule data is
            missing.
          </p>
        </div>
      )}

      {(candidate.required_skills_score != null ||
        candidate.preferred_skills_score != null ||
        candidate.skill_score_breakdown) && (
        <div className="mt-4 rounded-2xl border border-blue-100 bg-blue-50/60 px-4 py-3">
          <div className="mb-2 text-[12px] font-bold tracking-widest text-[#0064b9]">
            SKILL SCORES
          </div>
          <div className="mb-3 flex flex-wrap gap-2 text-[13px]">
            <span className="rounded-full bg-white px-3 py-1 font-semibold text-slate-800">
              Required:{" "}
              {formatSkillScore(
                candidate.required_skills_score,
                candidate.skill_score_breakdown?.required_skills?.applicable
              )}
            </span>
            <span className="rounded-full bg-white px-3 py-1 font-semibold text-slate-800">
              Preferred:{" "}
              {formatSkillScore(
                candidate.preferred_skills_score,
                candidate.skill_score_breakdown?.preferred_skills?.applicable
              )}
            </span>
          </div>
          {(["required_skills", "preferred_skills"] as const).map((key) => {
            const details = candidate.skill_score_breakdown?.[key];
            if (!details?.breakdown?.length) return null;
            return (
              <div key={key} className="mb-2 last:mb-0">
                <div className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  {key === "required_skills" ? "Required breakdown" : "Preferred breakdown"}
                </div>
                <ul className="space-y-1 text-[12px] text-slate-700">
                  {details.breakdown.map((item) => (
                    <li
                      key={`${candidate.provider_id}-${key}-${item.skill}`}
                      className="flex flex-wrap items-baseline gap-x-2"
                    >
                      <span className="font-medium">{item.skill}</span>
                      <span className="text-slate-500">rel {item.relevance_score}</span>
                      <span
                        className={
                          item.matched
                            ? "font-semibold text-emerald-700"
                            : "font-semibold text-rose-600"
                        }
                      >
                        {item.matched ? "matched" : "miss"}
                      </span>
                      <span className="text-slate-500">+{item.contribution}</span>
                    </li>
                  ))}
                </ul>
              </div>
            );
          })}
        </div>
      )}

      {(candidate.experience_score != null ||
        candidate.experience_coverage != null ||
        candidate.experience_score_breakdown) && (
        <div className="mt-4 rounded-2xl border border-violet-100 bg-violet-50/60 px-4 py-3">
          <div className="mb-2 text-[12px] font-bold tracking-widest text-violet-700">
            EXPERIENCE SCORES
          </div>
          <div className="mb-3 flex flex-wrap gap-2 text-[13px]">
            <span className="rounded-full bg-white px-3 py-1 font-semibold text-slate-800">
              Score:{" "}
              {formatSkillScore(
                candidate.experience_score,
                candidate.experience_score_breakdown?.applicable
              )}
            </span>
            <span className="rounded-full bg-white px-3 py-1 font-semibold text-slate-800">
              Coverage:{" "}
              {candidate.experience_coverage != null
                ? `${Number(candidate.experience_coverage).toFixed(1)}%`
                : "—"}
            </span>
            {candidate.experience_score_breakdown?.direction && (
              <span className="rounded-full bg-white px-3 py-1 font-semibold text-slate-600">
                {candidate.experience_score_breakdown.direction}
              </span>
            )}
            {candidate.experience_score_breakdown?.status &&
              candidate.experience_score_breakdown.status !== "ok" && (
                <span className="rounded-full bg-amber-100 px-3 py-1 font-semibold text-amber-800">
                  {candidate.experience_score_breakdown.status}
                </span>
              )}
          </div>
          {candidate.experience_score_breakdown?.configuration_error && (
            <p className="mb-3 text-[12px] text-amber-800">
              {candidate.experience_score_breakdown.configuration_error}
            </p>
          )}
          {candidate.experience_score_breakdown?.breakdown &&
            candidate.experience_score_breakdown.breakdown.length > 0 && (
              <ul className="space-y-1 text-[12px] text-slate-700">
                {candidate.experience_score_breakdown.breakdown.map((item) => {
                  const skillKey = item.skill_key || item.skill || "skill";
                  const relevance = item.relevance ?? item.relevance_score;
                  const years =
                    item.years ??
                    (item.years_experience == null
                      ? "unknown"
                      : item.years_experience);
                  const benchmark = item.benchmark_used ?? item.benchmark_years;
                  const score = item.calculated_score ?? item.score;
                  const dataStatus = item.data_status || item.evidence_status || "";
                  return (
                    <li
                      key={`${candidate.provider_id}-exp-${skillKey}`}
                      className="flex flex-wrap items-baseline gap-x-2"
                    >
                      <span className="font-medium">{skillKey}</span>
                      <span className="text-slate-500">rel {relevance}</span>
                      <span className="text-slate-500">
                        {years === "unknown" ? "years unknown" : `${years}y`}
                      </span>
                      <span className="text-slate-500">
                        B={benchmark == null ? "none" : benchmark}
                      </span>
                      <span
                        className={
                          dataStatus === "missing_experience" ||
                          dataStatus === "benchmark_not_configured"
                            ? "font-semibold text-amber-700"
                            : "font-semibold text-emerald-700"
                        }
                      >
                        {dataStatus}
                      </span>
                      <span className="text-slate-500">
                        E={score == null ? "n/a" : Number(score).toFixed(1)}
                      </span>
                    </li>
                  );
                })}
              </ul>
            )}
        </div>
      )}

      {(candidate.value_for_money_score != null ||
        candidate.value_for_money_status ||
        candidate.price_compatibility_score != null ||
        candidate.price_compatibility_status ||
        candidate.budget_score_breakdown) && (
        <div className="mt-4 rounded-2xl border border-amber-100 bg-amber-50/60 px-4 py-3">
          <div className="mb-2 text-[12px] font-bold tracking-widest text-amber-800">
            BUDGET SCORES
          </div>
          <div className="mb-3 flex flex-wrap gap-2 text-[13px]">
            <span className="rounded-full bg-white px-3 py-1 font-semibold text-slate-800">
              Value for money:{" "}
              {formatBudgetScore(
                candidate.value_for_money_score ??
                  candidate.budget_score_breakdown?.value_for_money_score,
                candidate.value_for_money_status ??
                  candidate.budget_score_breakdown?.value_for_money_status
              )}
            </span>
            <span className="rounded-full bg-white px-3 py-1 font-semibold text-slate-800">
              Price compatibility:{" "}
              {formatBudgetScore(
                candidate.price_compatibility_score ??
                  candidate.budget_score_breakdown?.price_compatibility_score,
                candidate.price_compatibility_status ??
                  candidate.budget_score_breakdown?.price_compatibility_status
              )}
            </span>
            {(candidate.budget_score_breakdown?.value_for_money_distinct_review_count !=
              null ||
              candidate.budget_score_breakdown?.value_for_money_evidence_count !=
                null) && (
              <span className="rounded-full bg-white px-3 py-1 font-semibold text-slate-600">
                Reviews:{" "}
                {candidate.budget_score_breakdown
                  ?.value_for_money_distinct_review_count ??
                  candidate.budget_score_breakdown
                    ?.value_for_money_evidence_count}
              </span>
            )}
          </div>
          <div className="flex flex-wrap gap-2 text-[12px] text-slate-600">
            <span className="rounded-full bg-white px-3 py-1">
              Customer budget:{" "}
              {candidate.budget_score_breakdown?.customer_budget_level || "—"}
            </span>
            <span className="rounded-full bg-white px-3 py-1">
              Provider prefs:{" "}
              {formatBudgetLevelsLabel(
                candidate.budget_score_breakdown?.preferred_budget_levels ||
                  candidate.preferred_budget_levels
              )}
            </span>
          </div>
          <p className="mt-3 text-[12px] leading-relaxed text-amber-900/80">
            Value for money comes from past reviews when available. Price
            compatibility is scored from the provider&apos;s preferred budget
            levels against the customer budget.
          </p>
        </div>
      )}

      {(candidate.reputation_parameter_scores ||
        candidate.reputation_score_breakdown ||
        candidate.reputation_score != null ||
        candidate.provider_reputation_score != null ||
        candidate.reputation_coverage != null ||
        candidate.provider_reputation_coverage != null) && (
        <div className="mt-4 rounded-2xl border border-teal-100 bg-teal-50/60 px-4 py-3">
          <div className="mb-2 text-[12px] font-bold tracking-widest text-teal-800">
            REPUTATION SCORE
          </div>
          <div className="mb-3 flex flex-wrap gap-2 text-[13px]">
            <span className="rounded-full bg-white px-3 py-1 font-semibold text-slate-800">
              Match:{" "}
              {formatReputationScore(
                candidate.reputation_score ?? candidate.provider_reputation_score
              )}
            </span>
            <span className="rounded-full bg-white px-3 py-1 font-semibold text-slate-800">
              Raw:{" "}
              {candidate.reputation_raw_score == null
                ? "n/a"
                : Number(candidate.reputation_raw_score).toFixed(1)}
            </span>
            <span className="rounded-full bg-white px-3 py-1 font-semibold text-slate-800">
              Coverage:{" "}
              {(candidate.reputation_coverage ??
                candidate.provider_reputation_coverage) != null
                ? `${Number(
                    candidate.reputation_coverage ??
                      candidate.provider_reputation_coverage
                  ).toFixed(1)}%`
                : "—"}
            </span>
            <span className="rounded-full bg-white px-3 py-1 font-semibold text-slate-800">
              Reviews: {candidate.reputation_distinct_review_count ?? "—"}
            </span>
            {(candidate.reputation_direction ||
              reputationParameterEntries(candidate)[0]?.[1]?.direction) && (
              <span className="rounded-full bg-white px-3 py-1 font-semibold text-slate-600">
                {candidate.reputation_direction ||
                  reputationParameterEntries(candidate)[0]?.[1]?.direction}
              </span>
            )}
          </div>
          <div className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
            Job-parameter evidence (weight-averaged)
          </div>
          {reputationParameterEntries(candidate).length === 0 ? (
            <p className="text-[12px] text-slate-500">
              No job parameters with review-aspect mappings were eligible.
            </p>
          ) : (
            reputationParameterEntries(candidate).map(([parameterKey, details]) => {
              const aspects = Object.entries(details.aspects || {});
              return (
                <div
                  key={`${candidate.provider_id}-rep-${parameterKey}`}
                  className="mb-3 last:mb-0"
                >
                  <div className="mb-1 flex flex-wrap items-baseline gap-x-2 text-[12px]">
                    <span className="font-mono font-semibold text-slate-800">
                      {parameterKey}
                    </span>
                    <span className="font-semibold text-slate-700">
                      {details.score == null
                        ? "no evidence"
                        : Number(details.score).toFixed(1)}
                    </span>
                    <span className="text-slate-500">
                      w={details.weight != null ? Number(details.weight).toFixed(1) : "—"}
                    </span>
                    {details.weight_share != null && details.score != null && (
                      <span className="text-slate-500">
                        share {(Number(details.weight_share) * 100).toFixed(0)}%
                      </span>
                    )}
                    <span className="text-slate-500">
                      {details.coverage != null
                        ? `${Number(details.coverage).toFixed(0)}% aspects`
                        : ""}
                    </span>
                  </div>
                  {aspects.length > 0 ? (
                    <ul className="space-y-1 text-[12px] text-slate-700">
                      {aspects.map(([aspectKey, aspect]) => (
                        <li
                          key={`${candidate.provider_id}-rep-${parameterKey}-${aspectKey}`}
                          className="flex flex-wrap items-baseline gap-x-2"
                        >
                          <span className="font-medium">{aspectKey}</span>
                          <span
                            className={
                              aspect.score == null
                                ? "font-semibold text-amber-700"
                                : "font-semibold text-teal-800"
                            }
                          >
                            {aspect.score == null
                              ? "no evidence"
                              : Number(aspect.score).toFixed(1)}
                          </span>
                          <span className="text-slate-500">
                            n={aspect.evidence_count ?? 0}
                          </span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-[12px] text-slate-500">No mapped aspects.</p>
                  )}
                </div>
              );
            })
          )}
        </div>
      )}

      {commonParameterEntries(candidate).length > 0 && (
        <div className="mt-4 rounded-2xl border border-rose-100 bg-rose-50/60 px-4 py-3">
          <div className="mb-2 text-[12px] font-bold tracking-widest text-rose-800">
            COMMON REVIEW PARAMETER SCORES
          </div>
          <p className="mb-3 text-[12px] leading-relaxed text-rose-900/80">
            Weighted request parameters without a dedicated scorer, scored from
            service-filtered review aspects. Missing evidence returns N/A and
            lowers coverage only.
          </p>
          {commonParameterEntries(candidate).map(([parameterKey, details]) => {
            const aspects = Object.entries(details.aspects || {});
            return (
              <div
                key={`${candidate.provider_id}-common-${parameterKey}`}
                className="mb-3 last:mb-0"
              >
                <div className="mb-1 flex flex-wrap items-baseline gap-x-2 text-[12px]">
                  <span className="font-mono font-semibold text-slate-800">
                    {parameterKey}
                  </span>
                  <span className="font-semibold text-slate-700">
                    {details.score == null
                      ? "N/A"
                      : Number(details.score).toFixed(1)}
                  </span>
                  <span className="text-slate-500">
                    coverage{" "}
                    {details.coverage != null
                      ? `${Number(details.coverage).toFixed(0)}%`
                      : "—"}
                  </span>
                  <span className="text-slate-500">
                    w=
                    {details.weight != null
                      ? Number(details.weight).toFixed(1)
                      : "—"}
                  </span>
                  <span className="text-slate-500">
                    reviews={details.distinct_review_count ?? 0}
                  </span>
                  {details.direction && (
                    <span className="text-slate-500">{details.direction}</span>
                  )}
                </div>
                {aspects.length > 0 ? (
                  <ul className="space-y-1 text-[12px] text-slate-700">
                    {aspects.map(([aspectKey, aspect]) => (
                      <li
                        key={`${candidate.provider_id}-common-${parameterKey}-${aspectKey}`}
                        className="flex flex-wrap items-baseline gap-x-2"
                      >
                        <span className="font-medium">{aspectKey}</span>
                        <span
                          className={
                            aspect.score == null
                              ? "font-semibold text-amber-700"
                              : "font-semibold text-rose-800"
                          }
                        >
                          {aspect.score == null
                            ? "no evidence"
                            : Number(aspect.score).toFixed(1)}
                        </span>
                        <span className="text-slate-500">
                          n={aspect.evidence_count ?? 0}
                        </span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-[12px] text-slate-500">No mapped aspects.</p>
                )}
              </div>
            );
          })}
        </div>
      )}

      {showExperience && (
        <p className="mt-4 text-[14px] leading-relaxed text-slate-600">
          {experienceText}
        </p>
      )}

      {clickable && (
        <div className="mt-auto pt-4 text-[13px] font-semibold text-[#0064b9]">
          View full profile →
        </div>
      )}
    </article>
  );
}

function ProviderProfilePanel({
  candidate,
  profile,
  profileLoading,
  profileError,
  canStartJob,
  startingJob,
  startError,
  startSuccess,
  onBack,
  onStartJob,
}: {
  candidate: CandidateProvider;
  profile: PublicProviderProfile | null;
  profileLoading: boolean;
  profileError: string | null;
  canStartJob: boolean;
  startingJob: boolean;
  startError: string | null;
  startSuccess: string | null;
  onBack: () => void;
  onStartJob: () => void;
}) {
  const presence = profile?.presence;
  const availability = profile?.availability || [];
  const experienceEntries =
    profile?.experience_data ||
    candidate.experience.map((entry) => ({
      service_type: entry.service_type,
      experience_description: entry.experience_description,
      skills: entry.skills,
    }));
  const recentReviews = profile?.recent_reviews || [];

  return (
    <div className="space-y-6">
      <button
        type="button"
        onClick={onBack}
        className="text-[15px] font-medium text-slate-600 transition-colors hover:text-slate-900"
      >
        ← Back to matches
      </button>

      <section className="rounded-[24px] border border-slate-200/60 bg-white px-8 py-7 shadow-sm">
        <div className="mb-2 flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="mb-2 text-[11px] font-bold tracking-widest text-slate-400">
              PROVIDER PROFILE
            </div>
            <h1 className="font-heading text-[28px] font-bold tracking-tight text-slate-900">
              {profile?.full_name || candidate.full_name || "Provider"}
            </h1>
          </div>
          <div className="flex flex-wrap gap-2">
            {candidate.rank != null && (
              <span className="rounded-full bg-emerald-600 px-3 py-1 text-[13px] font-semibold text-white">
                Rank #{candidate.rank}
              </span>
            )}
            {candidate.final_score != null && (
              <span className="rounded-full bg-slate-100 px-3 py-1 text-[13px] font-semibold text-slate-800">
                Score {Number(candidate.final_score).toFixed(1)}
              </span>
            )}
            {presence && (
              <span
                className={`rounded-full px-3 py-1 text-[13px] font-semibold ${
                  presence.status === "available"
                    ? "bg-emerald-50 text-emerald-700"
                    : presence.status === "busy"
                      ? "bg-amber-50 text-amber-800"
                      : "bg-slate-100 text-slate-600"
                }`}
              >
                {presence.status}
                {presence.reason ? ` · ${presence.reason}` : ""}
              </span>
            )}
          </div>
        </div>

        {(profile?.bio || candidate.bio) && (
          <p className="mt-3 max-w-3xl text-[15px] leading-relaxed text-slate-600">
            {profile?.bio || candidate.bio}
          </p>
        )}

        <div className="mt-5 grid gap-3 text-[14px] text-slate-700 sm:grid-cols-2">
          <div>
            <span className="font-semibold text-slate-500">Delivery:</span>{" "}
            {profile?.service_delivery_preference ||
              candidate.service_delivery_preference ||
              "—"}
          </div>
          <div>
            <span className="font-semibold text-slate-500">Radius:</span>{" "}
            {(profile?.service_radius_km ?? candidate.service_radius_km) != null
              ? `${profile?.service_radius_km ?? candidate.service_radius_km} km`
              : "—"}
          </div>
          <div>
            <span className="font-semibold text-slate-500">Budget preference:</span>{" "}
            {formatBudgetLevelsLabel(
              profile?.preferred_budget_levels ||
                candidate.preferred_budget_levels
            )}
          </div>
          <div>
            <span className="font-semibold text-slate-500">Reviews:</span>{" "}
            {profile?.average_rating != null
              ? `${Number(profile.average_rating).toFixed(1)} / 5 (${profile.total_reviews || 0})`
              : candidate.reputation_score != null
                ? `${Number(candidate.reputation_score).toFixed(1)} matching score`
                : "No reviews yet"}
          </div>
        </div>

        {(candidate.ranking_reason ||
          candidate.ranking_explanation?.ranking_reason) && (
          <div className="mt-5 rounded-2xl border border-emerald-100 bg-emerald-50/50 px-4 py-3">
            <div className="mb-1 text-[11px] font-bold tracking-widest text-emerald-800">
              WHY THIS MATCH
            </div>
            <p className="text-[13px] leading-relaxed text-slate-700">
              {candidate.ranking_reason ||
                candidate.ranking_explanation?.ranking_reason}
            </p>
          </div>
        )}
      </section>

      {profileLoading && (
        <div className="rounded-[24px] border border-slate-200/60 bg-white px-8 py-8 text-slate-600 shadow-sm">
          Loading full profile…
        </div>
      )}
      {profileError && (
        <div className="rounded-[24px] border border-amber-200 bg-amber-50 px-8 py-5 text-[14px] text-amber-800">
          {profileError}
        </div>
      )}

      <section className="rounded-[24px] border border-slate-200/60 bg-white px-8 py-6 shadow-sm">
        <h2 className="font-heading mb-3 text-[18px] font-bold text-slate-900">
          Skills & experience
        </h2>
        {experienceEntries.length === 0 ? (
          <p className="text-[14px] text-slate-500">No experience listed.</p>
        ) : (
          <div className="space-y-4">
            {experienceEntries.map((entry, index) => (
              <div
                key={`${entry.service_type || "service"}-${index}`}
                className="rounded-2xl border border-slate-100 bg-slate-50/70 px-4 py-3"
              >
                <div className="mb-1 text-[14px] font-semibold text-slate-800">
                  {entry.service_type || "Service"}
                </div>
                {entry.experience_description && (
                  <p className="mb-2 text-[13px] leading-relaxed text-slate-600">
                    {entry.experience_description}
                  </p>
                )}
                <div className="flex flex-wrap gap-1.5">
                  {(entry.skills || []).map((skill, skillIndex) => (
                    <span
                      key={`${skill.skill_name}-${skillIndex}`}
                      className="rounded-full bg-white px-2.5 py-1 text-[12px] text-slate-700"
                    >
                      {skill.skill_name}
                      {skill.years_experience != null
                        ? ` · ${skill.years_experience}y`
                        : ""}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="rounded-[24px] border border-slate-200/60 bg-white px-8 py-6 shadow-sm">
        <h2 className="font-heading mb-3 text-[18px] font-bold text-slate-900">
          Weekly availability
        </h2>
        {availability.length === 0 ? (
          <p className="text-[14px] text-slate-500">
            No weekly availability published.
          </p>
        ) : (
          <ul className="space-y-2 text-[14px] text-slate-700">
            {availability
              .filter((slot) => slot.is_available)
              .sort((a, b) => a.day_of_week - b.day_of_week)
              .map((slot) => (
                <li
                  key={`${slot.day_of_week}-${slot.start_time}`}
                  className="flex flex-wrap items-baseline gap-x-3 border-b border-slate-100 pb-2 last:border-0"
                >
                  <span className="min-w-24 font-semibold">
                    {WEEK_DAY_LABELS[slot.day_of_week] ||
                      `Day ${slot.day_of_week}`}
                  </span>
                  <span>
                    {slot.start_time.slice(0, 5)} – {slot.end_time.slice(0, 5)}
                  </span>
                  <span className="text-[12px] text-slate-500">
                    {slot.timezone}
                  </span>
                </li>
              ))}
          </ul>
        )}
      </section>

      <section className="rounded-[24px] border border-slate-200/60 bg-white px-8 py-6 shadow-sm">
        <h2 className="font-heading mb-3 text-[18px] font-bold text-slate-900">
          Recent reviews
        </h2>
        {recentReviews.length === 0 ? (
          <p className="text-[14px] text-slate-500">No reviews yet.</p>
        ) : (
          <div className="space-y-3">
            {recentReviews.map((review) => (
              <div
                key={review.id}
                className="rounded-2xl border border-slate-100 bg-slate-50/70 px-4 py-3"
              >
                <div className="mb-1 text-[13px] font-semibold text-slate-800">
                  {review.rating}/5
                </div>
                <p className="text-[13px] leading-relaxed text-slate-600">
                  {review.review_text || "No written review."}
                </p>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="rounded-[24px] border border-slate-200/60 bg-white px-8 py-6 shadow-sm">
        <h2 className="font-heading mb-2 text-[18px] font-bold text-slate-900">
          Start this job
        </h2>
        <p className="mb-4 max-w-2xl text-[14px] leading-relaxed text-slate-600">
          Starting the job creates a booking and marks the provider as busy.
          After the work is done, the provider marks complete, then you confirm
          and leave a review from your profile.
        </p>
        {startError && (
          <p className="mb-3 text-[14px] text-rose-700">{startError}</p>
        )}
        {startSuccess && (
          <p className="mb-3 text-[14px] text-emerald-700">{startSuccess}</p>
        )}
        <button
          type="button"
          disabled={!canStartJob || startingJob || Boolean(startSuccess)}
          onClick={onStartJob}
          className="rounded-2xl bg-[#0064b9] px-5 py-3 text-[15px] font-semibold text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-300"
        >
          {startingJob
            ? "Starting job…"
            : startSuccess
              ? "Job started"
              : canStartJob
                ? "Start job with this provider"
                : "Unavailable to start"}
        </button>
        {!canStartJob && presence?.status === "busy" && (
          <p className="mt-2 text-[13px] text-amber-700">
            This provider is currently busy with another job.
          </p>
        )}
      </section>
    </div>
  );
}

function MatchingsContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const requestId = searchParams.get("request_id");

  const [session, setSession] = useState<CustomerSession | null>(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [loading, setLoading] = useState(false);
  const [errorText, setErrorText] = useState<string | null>(null);
  const [result, setResult] = useState<MatchingResult | null>(null);
  const [candidates, setCandidates] = useState<CandidateProvider[]>([]);
  const [layoutMode, setLayoutMode] = useState<LayoutMode>("horizontal");
  const [selectedCandidate, setSelectedCandidate] =
    useState<CandidateProvider | null>(null);
  const [publicProfile, setPublicProfile] =
    useState<PublicProviderProfile | null>(null);
  const [profileLoading, setProfileLoading] = useState(false);
  const [profileError, setProfileError] = useState<string | null>(null);
  const [startingJob, setStartingJob] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);
  const [startSuccess, setStartSuccess] = useState<string | null>(null);
  const [showMoreMatches, setShowMoreMatches] = useState(false);

  const listRef = useRef<HTMLDivElement | null>(null);
  const layoutRef = useRef<AnimeLayout | null>(null);
  const pendingAnimRef = useRef(false);
  const animatingRef = useRef(false);
  const hasCandidatesRef = useRef(false);

  useEffect(() => {
    const existing = loadCustomerSession();
    if (!existing?.access_token) {
      router.replace("/");
      return;
    }
    setSession(existing);
    setCheckingAuth(false);
  }, [router]);

  useEffect(() => {
    if (!session || !requestId) return;

    let cancelled = false;

    const run = async () => {
      setLoading(true);
      setErrorText(null);
      try {
        const res = await fetch(
          `${API_BASE}/matchings/${encodeURIComponent(requestId)}/run`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              ...customerAuthHeaders(session),
            },
            body: JSON.stringify({
              chat_history: loadDraftChatHistory(session.user_id),
            }),
          }
        );
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          const detail =
            typeof data.detail === "string"
              ? data.detail
              : "Matching failed. Please try again.";
          throw new Error(detail);
        }
        if (!cancelled) {
          const matching = data as MatchingResult;
          const nextCandidates = matching.candidates || [];
          // Animate when later pipeline stages reorder an existing list.
          if (hasCandidatesRef.current && layoutRef.current) {
            layoutRef.current.record();
            pendingAnimRef.current = true;
          }
          setResult(matching);
          setCandidates(nextCandidates);
          hasCandidatesRef.current = nextCandidates.length > 0;
        }
      } catch (err) {
        if (!cancelled) {
          setErrorText(
            err instanceof Error ? err.message : "Matching failed. Please try again."
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    };

    void run();
    return () => {
      cancelled = true;
    };
  }, [session, requestId]);

  useEffect(() => {
    if (!listRef.current || candidates.length === 0) return;

    layoutRef.current?.revert();
    layoutRef.current = createLayout(listRef.current, {
      children: ".candidate-card",
      duration: 480,
      ease: "inOut(3)",
      properties: ["borderRadius", "boxShadow"],
    });

    return () => {
      layoutRef.current?.revert();
      layoutRef.current = null;
    };
  }, [candidates.length]);

  useLayoutEffect(() => {
    if (!pendingAnimRef.current || !layoutRef.current) return;
    pendingAnimRef.current = false;
    animatingRef.current = true;
    const timeline = layoutRef.current.animate({
      duration: 520,
      ease: "inOut(3)",
      delay: stagger(45, { from: "first" }),
    });
    timeline.then(() => {
      animatingRef.current = false;
    });
  }, [layoutMode, candidates]);

  const switchLayout = (mode: LayoutMode) => {
    if (mode === layoutMode) return;
    layoutRef.current?.record();
    pendingAnimRef.current = true;
    setLayoutMode(mode);
  };

  useEffect(() => {
    if (!session || !selectedCandidate) {
      setPublicProfile(null);
      setProfileError(null);
      setProfileLoading(false);
      return;
    }

    let cancelled = false;
    const loadProfile = async () => {
      setProfileLoading(true);
      setProfileError(null);
      setStartError(null);
      setStartSuccess(null);
      try {
        const res = await fetch(
          `${API_BASE}/providers/${encodeURIComponent(selectedCandidate.provider_id)}/public`,
          {
            headers: customerAuthHeaders(session),
          }
        );
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          throw new Error(
            typeof data?.detail === "string"
              ? data.detail
              : "Failed to load provider profile"
          );
        }
        if (!cancelled) {
          setPublicProfile(data as PublicProviderProfile);
        }
      } catch (err) {
        if (!cancelled) {
          setPublicProfile(null);
          setProfileError(
            err instanceof Error
              ? err.message
              : "Failed to load provider profile"
          );
        }
      } finally {
        if (!cancelled) setProfileLoading(false);
      }
    };

    void loadProfile();
    return () => {
      cancelled = true;
    };
  }, [session, selectedCandidate]);

  const onStartJob = async () => {
    if (!session || !selectedCandidate || !requestId) return;
    setStartingJob(true);
    setStartError(null);
    setStartSuccess(null);
    try {
      const res = await fetch(`${API_BASE}/customers/me/bookings`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...customerAuthHeaders(session),
        },
        body: JSON.stringify({
          provider_id: selectedCandidate.provider_id,
          request_id: requestId,
          duration_hours: 2,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(
          typeof data?.detail === "string"
            ? data.detail
            : "Failed to start job"
        );
      }
      setStartSuccess(
        "Job started. The provider is now busy. You can track progress in your profile."
      );
      setPublicProfile((prev) =>
        prev
          ? {
              ...prev,
              presence: {
                status: "busy",
                booking_id: typeof data?.id === "string" ? data.id : null,
              },
            }
          : prev
      );
      window.setTimeout(() => {
        router.push("/customer/profile");
      }, 1200);
    } catch (err) {
      setStartError(err instanceof Error ? err.message : "Failed to start job");
    } finally {
      setStartingJob(false);
    }
  };

  const topCandidates = candidates.slice(0, TOP_MATCH_COUNT);
  const moreCandidates = candidates.slice(TOP_MATCH_COUNT);
  const canStartSelectedJob =
    Boolean(selectedCandidate) &&
    publicProfile?.presence?.status !== "busy" &&
    !startSuccess;

  if (checkingAuth || !session) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#f3f7fa] font-sans text-slate-600">
        Checking session…
      </div>
    );
  }

  if (!requestId) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-[#f3f7fa] px-6 font-sans text-slate-700">
        <p>No service request was provided for matching.</p>
        <Link
          href="/request"
          className="rounded-2xl bg-[#0064b9] px-5 py-3 text-[15px] font-semibold text-white hover:bg-blue-700"
        >
          Back to request
        </Link>
      </div>
    );
  }

  const isHorizontal = layoutMode === "horizontal";

  return (
    <div className="min-h-screen bg-[#f3f7fa] font-sans text-slate-900">
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-6 py-4">
        <Link
          href="/request"
          className="text-[15px] font-medium text-slate-600 transition-colors hover:text-slate-900"
        >
          ← Back to request
        </Link>
        <div className="font-heading text-[18px] font-bold tracking-tight text-slate-900">
          Matchings
        </div>
        <div className="w-28" />
      </header>

      <main className="mx-auto w-full max-w-6xl px-6 pb-16">
        {!selectedCandidate && (
          <div className="mb-8 rounded-[24px] border border-slate-200/60 bg-white px-8 py-7 shadow-sm">
            <div className="mb-2 text-[11px] font-bold tracking-widest text-slate-400">
              PROVIDER MATCHING
            </div>
            <h1 className="font-heading mb-2 text-[28px] font-bold tracking-tight text-slate-900">
              Finding matching providers
            </h1>
            <p className="max-w-2xl text-[15px] leading-relaxed text-slate-600">
              Top 5 ranked providers are shown first. Open any card to review the
              full profile and start the job. Remaining eligible providers are under
              More eligible matches.
            </p>
            <div className="mt-4 text-[13px] text-slate-500">
              Request ID:{" "}
              <span className="font-mono text-slate-700">{requestId}</span>
            </div>
          </div>
        )}

        {loading && (
          <div className="rounded-[24px] border border-slate-200/60 bg-white px-8 py-12 text-center text-slate-600 shadow-sm">
            Running candidate retrieval…
          </div>
        )}

        {errorText && (
          <div className="rounded-[24px] border border-red-200 bg-red-50 px-8 py-6 text-[15px] text-red-700">
            {errorText}
          </div>
        )}

        {result && !loading && selectedCandidate && (
          <ProviderProfilePanel
            candidate={selectedCandidate}
            profile={publicProfile}
            profileLoading={profileLoading}
            profileError={profileError}
            canStartJob={canStartSelectedJob}
            startingJob={startingJob}
            startError={startError}
            startSuccess={startSuccess}
            onBack={() => {
              setSelectedCandidate(null);
              setPublicProfile(null);
              setProfileError(null);
              setStartError(null);
              setStartSuccess(null);
            }}
            onStartJob={() => {
              void onStartJob();
            }}
          />
        )}

        {result && !loading && !selectedCandidate && (
          <div className="space-y-6">
            <div className="rounded-[24px] border border-slate-200/60 bg-white px-8 py-6 shadow-sm">
              <div className="flex flex-wrap items-center gap-3">
                <span className="rounded-full bg-slate-100 px-3 py-1.5 text-[13px] font-semibold text-slate-700">
                  Stage: {result.stage}
                </span>
                <span className="rounded-full bg-blue-50 px-3 py-1.5 text-[13px] font-semibold text-[#0064b9]">
                  {result.candidate_count} eligible
                </span>
                <span className="rounded-full bg-rose-50 px-3 py-1.5 text-[13px] font-semibold text-rose-700">
                  {result.excluded_count || 0} soft-excluded
                </span>
                {(result.hard_excluded_count || 0) > 0 && (
                  <span className="rounded-full bg-slate-100 px-3 py-1.5 text-[13px] font-semibold text-slate-600">
                    {result.hard_excluded_count} hard-filtered
                  </span>
                )}
              </div>
              <div className="mt-5 grid gap-3 text-[14px] text-slate-700 sm:grid-cols-2">
                <div>
                  <span className="font-semibold text-slate-500">Service type:</span>{" "}
                  {result.service_type}
                </div>
                <div>
                  <span className="font-semibold text-slate-500">Delivery:</span>{" "}
                  {result.delivery_type || "—"}
                </div>
                <div>
                  <span className="font-semibold text-slate-500">Required skills:</span>{" "}
                  {skillLabels(result.required_skills)}
                </div>
                <div>
                  <span className="font-semibold text-slate-500">Preferred skills:</span>{" "}
                  {skillLabels(result.preferred_skills)}
                </div>
                <div>
                  <span className="font-semibold text-slate-500">Hard filters:</span>{" "}
                  {result.applied_constraints?.length
                    ? result.applied_constraints.join(", ")
                    : "—"}
                </div>
                <div>
                  <span className="font-semibold text-slate-500">Soft steps:</span>{" "}
                  {result.soft_steps_applied?.length
                    ? result.soft_steps_applied.join(", ")
                    : "skipped (≤10 after hard filters)"}
                </div>
                <div className="sm:col-span-2">
                  <span className="font-semibold text-slate-500">
                    Suitability factors:
                  </span>{" "}
                  {result.suitability_factors_evaluated?.length
                    ? result.suitability_factors_evaluated.join(", ")
                    : "—"}
                </div>
              </div>
            </div>

            {(result.job_matching_priorities?.length ||
              result.parameter_weights?.length ||
              result.weight_generation_status ||
              result.weight_generation_error) && (
              <div className="rounded-[24px] border border-slate-200/60 bg-white px-8 py-6 shadow-sm">
                <div className="mb-2 flex flex-wrap items-center gap-3">
                  <h2 className="font-heading text-[18px] font-bold text-slate-900">
                    Matching priorities for this job
                  </h2>
                  {result.weight_source && (
                    <span
                      className={`rounded-full px-3 py-1 text-[12px] font-semibold ${
                        result.weight_source === "cached"
                          ? "bg-emerald-50 text-emerald-700"
                          : "bg-amber-50 text-amber-800"
                      }`}
                    >
                      {result.weight_source === "cached"
                        ? "from DB cache"
                        : "generated"}
                    </span>
                  )}
                </div>
                <p className="mb-4 text-[13px] leading-relaxed text-slate-500">
                  Generated parameter weights used for every eligible provider.
                  Shown once here — not repeated in each provider card.
                </p>
                {result.weight_generation_error && (
                  <p className="mb-3 text-[14px] text-rose-700">
                    {result.weight_generation_error}
                  </p>
                )}
                {jobPriorityRows(result).length > 0 ? (
                  <ul className="space-y-2 text-[14px] text-slate-700">
                    {jobPriorityRows(result).map((item) => (
                      <li
                        key={item.parameter_key}
                        className="flex flex-wrap items-baseline gap-x-3 gap-y-1 border-b border-slate-100 pb-2 last:border-0"
                      >
                        <span className="font-semibold text-slate-900">
                          {item.parameter_name || item.parameter_key}
                        </span>
                        <span className="rounded-full bg-blue-50 px-2 py-0.5 text-[12px] font-semibold text-[#0064b9]">
                          {Number(item.weight).toFixed(0)}%
                        </span>
                        {item.reason && (
                          <span className="text-[13px] text-slate-500">
                            {item.reason}
                          </span>
                        )}
                      </li>
                    ))}
                  </ul>
                ) : (
                  !result.weight_generation_error && (
                    <p className="text-[14px] text-slate-500">
                      No matching priorities available.
                    </p>
                  )
                )}
              </div>
            )}

            <div className="inline-flex rounded-2xl border border-slate-200 bg-white p-1 shadow-sm">
              <button
                type="button"
                onClick={() => switchLayout("vertical")}
                className={`rounded-xl px-4 py-2 text-[13px] font-semibold transition-colors ${
                  layoutMode === "vertical"
                    ? "bg-[#0064b9] text-white"
                    : "text-slate-600 hover:bg-slate-50"
                }`}
              >
                Vertical
              </button>
              <button
                type="button"
                onClick={() => switchLayout("horizontal")}
                className={`rounded-xl px-4 py-2 text-[13px] font-semibold transition-colors ${
                  layoutMode === "horizontal"
                    ? "bg-[#0064b9] text-white"
                    : "text-slate-600 hover:bg-slate-50"
                }`}
              >
                Horizontal
              </button>
            </div>

            <section className="space-y-3">
              <h2 className="font-heading text-[18px] font-bold text-slate-900">
                Top matches
              </h2>
              <p className="text-[13px] text-slate-500">
                Click any provider card to open their full profile and start the job.
              </p>
              {candidates.length === 0 ? (
                <div className="rounded-[24px] border border-dashed border-slate-200 bg-white px-8 py-10 text-center text-slate-500 shadow-sm">
                  No providers remain after eligibility shortlisting for this request.
                </div>
              ) : (
                <div
                  ref={listRef}
                  className={
                    isHorizontal
                      ? "grid grid-cols-1 items-stretch gap-4 overflow-x-hidden sm:grid-cols-2 lg:grid-cols-3"
                      : "flex flex-col gap-4 overflow-x-hidden"
                  }
                >
                  {topCandidates.map((candidate) => (
                    <CandidateCard
                      key={candidate.provider_id}
                      candidate={candidate}
                      onSelect={setSelectedCandidate}
                    />
                  ))}
                </div>
              )}
            </section>

            {moreCandidates.length > 0 && (
              <section className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h2 className="font-heading text-[18px] font-bold text-slate-900">
                    More eligible matches
                  </h2>
                  <button
                    type="button"
                    onClick={() => setShowMoreMatches((open) => !open)}
                    className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-[13px] font-semibold text-slate-700 shadow-sm hover:bg-slate-50"
                  >
                    {showMoreMatches
                      ? "Hide more matches"
                      : `Show ${moreCandidates.length} more`}
                  </button>
                </div>
                {showMoreMatches && (
                  <div
                    className={
                      isHorizontal
                        ? "grid grid-cols-1 items-stretch gap-4 overflow-x-hidden sm:grid-cols-2 lg:grid-cols-3"
                        : "flex flex-col gap-4 overflow-x-hidden"
                    }
                  >
                    {moreCandidates.map((candidate) => (
                      <CandidateCard
                        key={candidate.provider_id}
                        candidate={candidate}
                        onSelect={setSelectedCandidate}
                      />
                    ))}
                  </div>
                )}
              </section>
            )}

            {(result.excluded_candidates?.length || 0) > 0 && (
              <section className="space-y-3">
                <h2 className="font-heading text-[18px] font-bold text-slate-900">
                  Excluded providers
                </h2>
                <div
                  className={
                    isHorizontal
                      ? "grid grid-cols-1 items-stretch gap-4 overflow-x-hidden sm:grid-cols-2 lg:grid-cols-3"
                      : "flex flex-col gap-4 overflow-x-hidden"
                  }
                >
                  {result.excluded_candidates?.map((item) => (
                    <CandidateCard
                      key={`excluded-${item.provider.provider_id}`}
                      candidate={item.provider}
                      badge="Excluded"
                      badgeClassName="bg-rose-50 text-rose-700"
                      reasons={item.reasons}
                      onSelect={setSelectedCandidate}
                    />
                  ))}
                </div>
              </section>
            )}
          </div>
        )}
      </main>
    </div>
  );
}

export default function MatchingsPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-[#f3f7fa] font-sans text-slate-600">
          Loading matchings…
        </div>
      }
    >
      <MatchingsContent />
    </Suspense>
  );
}

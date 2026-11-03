from pydantic import BaseModel, Field, field_validator, model_validator
from typing import List, Literal, Optional, Dict, Any
from uuid import UUID
from datetime import datetime, timezone

ServiceDeliveryPreference = Literal["in_person", "remote", "hybrid"]

# Same allowed values as parameter_keys.budget (customer request parameter).
# Providers may select one or more; selecting all three means "All".
BudgetLevel = Literal["low", "medium", "high"]
BUDGET_LEVELS: tuple[BudgetLevel, ...] = ("low", "medium", "high")

class RuntimeContextBody(BaseModel):
    timezone: str = Field(..., description="Browser IANA timezone identifier")
    current_datetime: str = Field(
        ...,
        description="Current ISO 8601 datetime from the browser",
    )


class ConfirmedLocationBody(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    address: str = Field(..., min_length=1)
    location_confirmed: bool = Field(
        ...,
        description="Must be true; only customer-confirmed map selections are accepted.",
    )

    @field_validator("location_confirmed")
    @classmethod
    def must_be_confirmed(cls, value: bool) -> bool:
        if value is not True:
            raise ValueError("location_confirmed must be true")
        return value


class CustomerRequestBody(BaseModel):
    customer_message: str = Field(..., description="Latest customer message")
    previous_response: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Complete previous validated Refinement Agent response from localStorage",
    )
    runtime_context: RuntimeContextBody = Field(
        ...,
        description="Browser timezone and current datetime. Not the service location timezone.",
    )
    location: Optional[ConfirmedLocationBody] = Field(
        default=None,
        description=(
            "Optional customer-confirmed service location from the Geoapify map picker. "
            "Merged into the refinement request before the agent runs."
        ),
    )


class ServiceRequestCreate(BaseModel):
    raw_description: str = Field(..., description="The initial natural language description from the customer")
    customer_id: Optional[UUID] = None # Will be derived from auth token in production

class ClarificationQuestion(BaseModel):
    id: str
    field: str = Field(..., description="The category/field this question is targeting (e.g., BUDGET, LOCATION)")
    question: str = Field(..., description="The actual question to ask the user")

class ServiceRequestRefinementResponse(BaseModel):
    request_id: UUID
    status: str = Field(..., description="Status: 'draft', 'refining', 'ready_for_evaluation'")
    collected_info: Dict[str, Any] = Field(default_factory=dict, description="Structured info collected so far")
    questions: List[ClarificationQuestion] = Field(default_factory=list, description="Follow-up questions to ask the user")

class CustomerAnswer(BaseModel):
    question_id: str
    answer: str

class ServiceRequestRefineSubmit(BaseModel):
    answers: List[CustomerAnswer]
    additional_context: Optional[str] = None


class ConfirmServiceRequestBody(BaseModel):
    """Persist a ready_for_review refinement payload before matching starts."""

    raw_description: str = Field(
        ...,
        min_length=1,
        description="Original customer request text from the chat draft",
    )
    previous_response: Dict[str, Any] = Field(
        ...,
        description="Complete ready_for_review RefinementSuccess payload from localStorage",
    )

    @field_validator("raw_description")
    @classmethod
    def strip_raw_description(cls, value: str) -> str:
        text = value.strip()
        if not text:
            raise ValueError("raw_description is required")
        return text

    @model_validator(mode="after")
    def validate_ready_for_review(self) -> "ConfirmServiceRequestBody":
        response = self.previous_response
        if response.get("status") != "success":
            raise ValueError("previous_response.status must be 'success'")
        if response.get("refinement_status") != "ready_for_review":
            raise ValueError(
                "previous_response.refinement_status must be 'ready_for_review'"
            )
        updated = response.get("updated_request")
        if not isinstance(updated, dict):
            raise ValueError("previous_response.updated_request must be an object")
        parameters = updated.get("parameters")
        if not isinstance(parameters, dict) or not parameters:
            raise ValueError("previous_response must include updated_request.parameters")
        service_type = parameters.get("service_type")
        service_value = (
            service_type.get("value")
            if isinstance(service_type, dict)
            else service_type
        )
        if not (isinstance(service_value, str) and service_value.strip()):
            raise ValueError("service_type is required before matching")
        return self


class ConfirmServiceRequestResponse(BaseModel):
    request_id: str
    status: str
    matching_status: str
    service_type: Optional[str] = None


class MatchingCandidatesResponse(BaseModel):
    service_request_id: str
    stage: str
    completed_stages: List[str]
    pending_stages: List[str]
    service_type: str
    service_type_id: str
    delivery_type: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    required_skills: List[Dict[str, Any]] = Field(default_factory=list)
    preferred_skills: List[Dict[str, Any]] = Field(default_factory=list)
    applied_constraints: List[str] = Field(default_factory=list)
    soft_steps_applied: List[str] = Field(default_factory=list)
    skills_considered: List[str] = Field(default_factory=list)
    hard_excluded_count: int = 0
    candidate_count: int
    candidates: List[Dict[str, Any]] = Field(default_factory=list)
    excluded_count: int = 0
    excluded_candidates: List[Dict[str, Any]] = Field(default_factory=list)
    unknown_count: int = 0
    unknown_candidates: List[Dict[str, Any]] = Field(default_factory=list)
    # Suitability factor scorers applied after eligibility + weights.
    suitability_factors_evaluated: List[str] = Field(default_factory=list)
    # Context-aware weights: loaded from DB cache or generated once by the agent.
    weight_generation_status: Optional[str] = None
    weight_generation_error: Optional[str] = None
    weight_source: Optional[str] = None  # "cached" | "generated"
    parameter_weights: List[Dict[str, Any]] = Field(default_factory=list)


class MatchingRunBody(BaseModel):
    """Optional runtime inputs for POST /matchings/{id}/run."""

    chat_history: List[Dict[str, str]] = Field(
        default_factory=list,
        description=(
            "Conversation turns from matchsys.request.draft.{user_id}.chatHistory "
            "for context-aware weight generation."
        ),
    )


class ProviderAuthBody(BaseModel):
    email: str = Field(..., min_length=3, description="Provider email address")
    password: str = Field(..., min_length=6, description="Account password")

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        email = value.strip().lower()
        if "@" not in email or "." not in email.split("@")[-1]:
            raise ValueError("Invalid email address")
        return email


class ProviderSessionResponse(BaseModel):
    user_id: str
    email: str
    role: str = "provider"
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    expires_at: Optional[int] = None
    message: Optional[str] = None


class CustomerAuthBody(BaseModel):
    email: str = Field(..., min_length=3, description="Customer email address")
    password: str = Field(..., min_length=6, description="Account password")

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        email = value.strip().lower()
        if "@" not in email or "." not in email.split("@")[-1]:
            raise ValueError("Invalid email address")
        return email


class CustomerSessionResponse(BaseModel):
    user_id: str
    email: str
    role: str = "customer"
    access_token: Optional[str] = None
    refresh_token: Optional[str] = None
    expires_at: Optional[int] = None
    message: Optional[str] = None


class CustomerProfileBody(BaseModel):
    """Customer onboarding: name, bio, and optional map location."""

    name: str = Field(..., min_length=1, max_length=200)
    bio: Optional[str] = Field(default=None, max_length=4000)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lon: Optional[float] = Field(default=None, ge=-180, le=180)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("name is required")
        return name

    @field_validator("bio")
    @classmethod
    def strip_bio(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        bio = value.strip()
        return bio or None

    @model_validator(mode="after")
    def validate_coordinates(self) -> "CustomerProfileBody":
        if (self.lat is None) != (self.lon is None):
            raise ValueError("lat and lon must be provided together")
        return self


class CustomerProfileResponse(BaseModel):
    user_id: str
    name: Optional[str] = None
    bio: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class ProviderProfileBasicsBody(BaseModel):
    """Step 1 of provider onboarding: identity, bio, delivery mode, optional location."""

    full_name: str = Field(..., min_length=1, max_length=200)
    bio: Optional[str] = Field(default=None, max_length=4000)
    service_delivery_preference: ServiceDeliveryPreference
    preferred_budget_levels: List[BudgetLevel] = Field(
        ...,
        min_length=1,
        description=(
            "Budget levels this provider prefers to serve, using the same values "
            "as parameter_keys.budget (low/medium/high). Select all three for All."
        ),
    )
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    service_radius_km: Optional[float] = Field(default=None, gt=0)

    @field_validator("full_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("full_name is required")
        return name

    @field_validator("bio")
    @classmethod
    def strip_bio(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        bio = value.strip()
        return bio or None

    @field_validator("preferred_budget_levels")
    @classmethod
    def normalize_budget_levels(cls, value: List[BudgetLevel]) -> List[BudgetLevel]:
        seen: set[str] = set()
        normalized: List[BudgetLevel] = []
        for raw in value:
            level = str(raw or "").strip().lower()
            if level not in BUDGET_LEVELS:
                raise ValueError(
                    f"preferred_budget_levels must use budget parameter values: "
                    f"{list(BUDGET_LEVELS)}"
                )
            if level in seen:
                continue
            seen.add(level)
            normalized.append(level)  # type: ignore[arg-type]
        if not normalized:
            raise ValueError("Select at least one preferred budget level")
        # Keep stable order matching parameter_keys.budget allowed_values.
        return [level for level in BUDGET_LEVELS if level in seen]

    @model_validator(mode="after")
    def validate_location_for_delivery(self) -> "ProviderProfileBasicsBody":
        needs_location = self.service_delivery_preference in ("in_person", "hybrid")
        if needs_location:
            if self.latitude is None or self.longitude is None:
                raise ValueError(
                    "latitude and longitude are required for in_person and hybrid delivery"
                )
            if self.service_radius_km is None:
                raise ValueError(
                    "service_radius_km is required for in_person and hybrid delivery"
                )
        else:
            self.latitude = None
            self.longitude = None
            self.service_radius_km = None
        return self


class ProviderAvailabilitySlot(BaseModel):
    day_of_week: int = Field(..., ge=0, le=6, description="0=Monday … 6=Sunday")
    start_time: str = Field(..., min_length=4, description="HH:MM or HH:MM:SS")
    end_time: str = Field(..., min_length=4, description="HH:MM or HH:MM:SS")
    is_available: bool = True

    @field_validator("start_time", "end_time")
    @classmethod
    def normalize_time(cls, value: str) -> str:
        text = value.strip()
        parts = text.split(":")
        if len(parts) not in (2, 3):
            raise ValueError("Time must be HH:MM or HH:MM:SS")
        try:
            hour = int(parts[0])
            minute = int(parts[1])
            second = int(parts[2]) if len(parts) == 3 else 0
        except ValueError as exc:
            raise ValueError("Time must be HH:MM or HH:MM:SS") from exc
        if not (0 <= hour <= 23 and 0 <= minute <= 59 and 0 <= second <= 59):
            raise ValueError("Invalid time value")
        return f"{hour:02d}:{minute:02d}:{second:02d}"


class ProviderAvailabilityBody(BaseModel):
    timezone: str = Field(..., min_length=1)
    slots: List[ProviderAvailabilitySlot] = Field(..., min_length=1)

    @field_validator("timezone")
    @classmethod
    def strip_timezone(cls, value: str) -> str:
        tz = value.strip()
        if not tz:
            raise ValueError("timezone is required")
        return tz

    @model_validator(mode="after")
    def validate_slots(self) -> "ProviderAvailabilityBody":
        seen: set[int] = set()
        available_count = 0
        for slot in self.slots:
            if slot.day_of_week in seen:
                raise ValueError(
                    f"Duplicate day_of_week entry: {slot.day_of_week}"
                )
            seen.add(slot.day_of_week)
            if slot.is_available:
                available_count += 1
                if slot.start_time >= slot.end_time:
                    raise ValueError(
                        f"start_time must be before end_time for day {slot.day_of_week}"
                    )
        if available_count == 0:
            raise ValueError("Select at least one available day")
        return self


class ProviderAvailabilitySlotResponse(BaseModel):
    day_of_week: int
    start_time: str
    end_time: str
    is_available: bool = True
    timezone: str


class ProviderProfileResponse(BaseModel):
    id: str
    user_id: str
    full_name: str
    bio: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    service_radius_km: Optional[float] = None
    service_delivery_preference: Optional[ServiceDeliveryPreference] = None
    preferred_budget_levels: Optional[List[BudgetLevel]] = None
    experience_data: Optional[List[Dict[str, Any]]] = None
    availability: Optional[List[ProviderAvailabilitySlotResponse]] = None
    is_active: bool = False
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class ProviderCapabilitiesBody(BaseModel):
    provider_message: str = Field(..., min_length=1)
    previous_response: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Previous validated capabilities agent response from the client.",
    )


class ProviderExperienceConfirmBody(BaseModel):
    experience: List[Dict[str, Any]] = Field(..., min_length=1)


class ProviderUnavailabilityBody(BaseModel):
    start_datetime: datetime = Field(
        ..., description="Unavailability start (ISO 8601, timezone-aware preferred)"
    )
    end_datetime: datetime = Field(
        ..., description="Unavailability end (ISO 8601, timezone-aware preferred)"
    )
    timezone: str = Field(..., min_length=1, description="IANA timezone identifier")
    reason: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("timezone")
    @classmethod
    def strip_timezone(cls, value: str) -> str:
        tz = value.strip()
        if not tz:
            raise ValueError("timezone is required")
        return tz

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        reason = value.strip()
        return reason or None

    @model_validator(mode="after")
    def validate_period(self) -> "ProviderUnavailabilityBody":
        start = self.start_datetime
        end = self.end_datetime
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
            self.start_datetime = start
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)
            self.end_datetime = end
        if end <= start:
            raise ValueError("end_datetime must be after start_datetime")
        return self


class ProviderUnavailabilityResponse(BaseModel):
    id: str
    provider_id: str
    start_datetime: str
    end_datetime: str
    timezone: str
    reason: Optional[str] = None
    created_at: Optional[str] = None


class ProviderPresenceStatusResponse(BaseModel):
    status: Literal["available", "busy", "unavailable"]
    reason: Optional[str] = None
    unavailability_id: Optional[str] = None
    booking_id: Optional[str] = None


BookingStatus = Literal[
    "pending",
    "confirmed",
    "in_progress",
    "awaiting_customer_confirmation",
    "completed",
    "cancelled",
    "rejected",
]


class StartBookingBody(BaseModel):
    """Customer selects a matched provider and starts the job."""

    provider_id: str = Field(
        ...,
        min_length=1,
        description="provider_profiles.id of the chosen provider",
    )
    request_id: str = Field(
        ...,
        min_length=1,
        description="service_requests.id for the matched request",
    )
    duration_hours: float = Field(
        default=2.0,
        gt=0,
        le=72,
        description="Planned job duration used for booking end_datetime",
    )

    @field_validator("provider_id", "request_id")
    @classmethod
    def strip_ids(cls, value: str) -> str:
        text = value.strip()
        if not text:
            raise ValueError("id is required")
        return text


class BookingResponse(BaseModel):
    id: str
    provider_id: str
    provider_name: Optional[str] = None
    customer_id: str
    customer_name: Optional[str] = None
    request_id: str
    request_description: Optional[str] = None
    start_datetime: Optional[str] = None
    end_datetime: Optional[str] = None
    status: BookingStatus
    created_at: Optional[str] = None
    can_provider_complete: bool = False
    can_customer_complete: bool = False
    can_review: bool = False
    has_review: bool = False
    review_id: Optional[str] = None
    review_aspect_count: int = 0
    can_retry_structuring: bool = False


class PublicProviderReviewSummary(BaseModel):
    id: str
    rating: int
    review_text: Optional[str] = None
    created_at: Optional[str] = None


class PublicProviderProfileResponse(BaseModel):
    """Customer-facing provider profile used after matching selection."""

    id: str
    full_name: str
    bio: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    service_radius_km: Optional[float] = None
    service_delivery_preference: Optional[ServiceDeliveryPreference] = None
    preferred_budget_levels: Optional[List[BudgetLevel]] = None
    experience_data: Optional[List[Dict[str, Any]]] = None
    availability: Optional[List[ProviderAvailabilitySlotResponse]] = None
    is_active: bool = False
    presence: Optional[ProviderPresenceStatusResponse] = None
    average_rating: Optional[float] = None
    total_reviews: int = 0
    recent_reviews: List[PublicProviderReviewSummary] = Field(default_factory=list)
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class ProviderReviewBody(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    review_text: str = Field(..., min_length=1, max_length=5000)

    @field_validator("review_text")
    @classmethod
    def strip_review_text(cls, value: str) -> str:
        text = value.strip()
        if not text:
            raise ValueError("review_text is required for review structuring")
        return text


class ProviderReviewResponse(BaseModel):
    id: str
    provider_id: str
    customer_user_id: Optional[str] = None
    booking_id: Optional[str] = None
    rating: int
    review_text: Optional[str] = None
    created_at: Optional[str] = None
    structuring_status: Optional[str] = None
    structuring_detail: Optional[Any] = None

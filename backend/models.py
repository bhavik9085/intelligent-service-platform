from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime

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

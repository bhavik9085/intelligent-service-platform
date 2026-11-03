"""
AI Engine — FastAPI Application

Exposes:
  GET  /                            — health check
  POST /request                     — complete request-refinement workflow
  POST /reviews/structure           — complete review-structuring workflow
  POST /agents/refine               — invoke Request Refinement Agent
  POST /agents/schema-review        — invoke Schema Review Agent
  POST /agents/structure-review     — invoke Review Structuring Agent
  POST /agents/review-aspects-approval — invoke Review Aspect Approval Agent
  POST /agents/context-aware-weights — invoke Context-Aware Weight Generation Agent
  POST /admin/context/refresh       — manually trigger a context refresh
  GET  /admin/context/status        — show current cached context versions

Lifespan:
  - Loads (or generates) agent context from Supabase on startup.
  - Starts the nightly APScheduler refresh job.
  - Shuts down the scheduler gracefully on exit.
"""

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from agents.context_aware_weight_generation_agent import (
    ContextAwareWeightGenerationAgentError,
    run_context_aware_weight_generation_agent,
)
from agents.refinement_agent import RefinementAgentError, run_refinement_agent
from agents.review_aspects_approval_agent import (
    ReviewAspectsApprovalAgentError,
    run_review_aspects_approval_agent,
)
from agents.review_structuring_agent import (
    ReviewStructuringAgentError,
    run_review_structuring_agent,
)
from agents.schema_review_agent import SchemaReviewAgentError, run_schema_review_agent
from context.manager import get_context, load_on_startup, refresh_context
from context.scheduler import start_scheduler, stop_scheduler
from workflow.errors import ClientStateError, SchemaRegistrationError, WorkflowError
from workflow.orchestrator import handle_refinement_request
from workflow.review_aspects_approval import load_existing_mappings
from workflow.review_aspects_store import store_review_aspects
from workflow.review_structuring_orchestrator import (
    handle_review_structuring_request,
)

# Re-use the Supabase client from the backend package when run inside the
# monorepo, or fall back to a local database.py equivalent.
try:
    import sys
    import pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "backend"))
    from database import supabase as _supabase_client  # type: ignore[import]
except Exception:
    from database import supabase as _supabase_client  # type: ignore[import]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle management."""
    if _supabase_client is None:
        raise RuntimeError(
            "Supabase client is not initialised. "
            "Check SUPABASE_URL and SUPABASE_KEY environment variables."
        )

    # Load or generate context on startup.
    await load_on_startup(_supabase_client)

    # Start the nightly context refresh scheduler.
    start_scheduler(_supabase_client)

    logger.info("AI Engine started successfully.")
    yield

    # Shutdown.
    stop_scheduler()
    logger.info("AI Engine shut down.")


# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------


app = FastAPI(
    title="Intelligent Service Platform — AI Engine",
    description=(
        "Hosts the Request Refinement Agent and Schema Review Agent. "
        "Manages agent context generation, storage, and caching."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Request / Response Models
# ---------------------------------------------------------------------------


class RefinementRequest(BaseModel):
    workflow_stage: str
    customer_message: str
    current_request: dict[str, Any] = {}
    approval_mappings: list[Any] = []


class SchemaReviewRequest(BaseModel):
    proposed_keys: list[dict[str, Any]] = []
    proposed_taxonomy_entries: list[dict[str, Any]] = []


class ReviewAspectsApprovalRequest(BaseModel):
    proposed_aspects: list[dict[str, Any]] = []
    service_type: str | None = None


class RuntimeContextBody(BaseModel):
    timezone: str
    current_datetime: str


class ConfirmedLocationBody(BaseModel):
    latitude: float
    longitude: float
    address: str
    location_confirmed: bool


class CustomerRequestBody(BaseModel):
    customer_message: str
    previous_response: dict[str, Any] | None = None
    runtime_context: RuntimeContextBody
    location: ConfirmedLocationBody | None = None


class ReviewStructuringBody(BaseModel):
    review_text: str
    review_id: str | None = None
    provider_id: str | None = None
    rating: float | None = None
    service_type: str | None = None


class ReviewStructuringAgentRequest(BaseModel):
    review_text: str
    review_id: str | None = None
    provider_id: str | None = None
    rating: float | None = None
    service_type: str | None = None
    approval_mappings: list[Any] = []


class ChatHistoryMessage(BaseModel):
    role: str
    text: str = ""


class ContextAwareWeightsRequest(BaseModel):
    """
    Runtime input for context-aware weight generation.

    ``updated_request`` / ``matching_roles`` come from the latest refinement
    success payload (post step-2 structured request). ``chat_history`` is the
    ``chatHistory`` array from ``matchsys.request.draft.{user_id}``.
    """

    updated_request: dict[str, Any] = Field(default_factory=dict)
    matching_roles: dict[str, Any] = Field(default_factory=dict)
    chat_history: list[ChatHistoryMessage] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.get("/", tags=["Health"])
def health_check():
    return {"status": "ok", "service": "AI Engine"}


@app.post("/request", tags=["Request Refinement"])
async def refine_customer_request(body: CustomerRequestBody):
    """
    Complete request-refinement workflow.

    The frontend sends the latest customer message and, on subsequent
    turns, the complete previous validated Refinement Agent response from
    localStorage. Conversation state is not persisted in the database.
    """
    if _supabase_client is None:
        raise HTTPException(status_code=500, detail="Database not configured.")

    try:
        location_payload = (
            body.location.model_dump() if body.location is not None else None
        )
        return await handle_refinement_request(
            _supabase_client,
            customer_message=body.customer_message,
            previous_response=body.previous_response,
            runtime_context={
                "timezone": body.runtime_context.timezone,
                "current_datetime": body.runtime_context.current_datetime,
            },
            location=location_payload,
        )
    except ClientStateError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except WorkflowError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@app.post("/reviews/structure", tags=["Review Structuring"])
async def structure_customer_review(body: ReviewStructuringBody):
    """
    Complete review-structuring workflow.

    Loads parameter_keys, runs the Review Structuring Agent, validates the
    response, resolves approval_required proposals via Review Aspect Approval
    (storing approved keys in parameter_keys and validated associations in
    parameter_review_aspect_mapping), then persists each structured aspect
    into provider_review_aspects. ``review_id`` must be a UUID that already
    exists in provider_reviews.
    """
    if _supabase_client is None:
        raise HTTPException(status_code=500, detail="Database not configured.")

    try:
        return await handle_review_structuring_request(
            _supabase_client,
            review_text=body.review_text,
            review_id=body.review_id,
            provider_id=body.provider_id,
            rating=body.rating,
            service_type=body.service_type,
        )
    except ClientStateError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except WorkflowError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@app.post("/agents/refine", tags=["Agents"])
async def refine_request(body: RefinementRequest):
    """
    Invoke the Request Refinement Agent.

    Retrieves the current agent context from cache (with a lightweight
    version check), assembles the runtime payload, calls the Groq API,
    and returns the structured JSON response.
    """
    if _supabase_client is None:
        raise HTTPException(status_code=500, detail="Database not configured.")

    try:
        ctx = await get_context(_supabase_client)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    payload = {
        "workflow_stage": body.workflow_stage,
        "customer_message": body.customer_message,
        "current_request": body.current_request,
        "parameter_registry": ctx.parameter_registry,
        "service_taxonomy": ctx.service_taxonomy,
        "approval_mappings": body.approval_mappings,
    }

    try:
        result = run_refinement_agent(payload)
    except RefinementAgentError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return result


@app.post("/agents/structure-review", tags=["Agents"])
async def structure_review_direct(body: ReviewStructuringAgentRequest):
    """
    Invoke the Review Structuring Agent directly (no approval loop).

    On ``status=success``, aspects are normalized to the
    ``provider_review_aspects`` row shape and stored when ``review_id`` is a
    valid UUID that exists in ``provider_reviews``.

    Prefer POST /reviews/structure for production (includes aspect approval).
    """
    if _supabase_client is None:
        raise HTTPException(status_code=500, detail="Database not configured.")

    try:
        ctx = await get_context(_supabase_client)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    payload = {
        "review_id": body.review_id,
        "provider_id": body.provider_id,
        "rating": body.rating,
        "review_text": body.review_text,
        "service_type": body.service_type,
        "parameter_registry": ctx.parameter_registry,
        "approval_mappings": body.approval_mappings,
    }

    try:
        result = run_review_structuring_agent(payload)
    except ReviewStructuringAgentError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    if result.get("status") != "success":
        return result

    try:
        stored = store_review_aspects(
            _supabase_client,
            review_id=body.review_id or result.get("review_id"),
            aspects=result.get("aspects") or [],
        )
    except ClientStateError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except SchemaRegistrationError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    result = dict(result)
    result["aspects"] = [
        {
            "aspect_key": row["aspect_key"],
            "aspect_value": row.get("aspect_value"),
            "sentiment": row["sentiment"],
            "evidence_text": row["evidence_text"],
            "confidence": row.get("confidence"),
        }
        for row in stored
    ]
    result["stored_aspect_count"] = len(stored)
    return result


@app.post("/agents/schema-review", tags=["Agents"])
async def review_schema(body: SchemaReviewRequest):
    """
    Invoke the Schema Review Agent.

    Retrieves the current agent context, assembles the payload with proposed
    keys and taxonomy entries, calls the Groq API, and returns the review JSON.
    """
    if _supabase_client is None:
        raise HTTPException(status_code=500, detail="Database not configured.")

    try:
        ctx = await get_context(_supabase_client)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    payload = {
        "parameter_registry": ctx.parameter_registry,
        "service_taxonomy": ctx.service_taxonomy,
        "proposed_keys": body.proposed_keys,
        "proposed_taxonomy_entries": body.proposed_taxonomy_entries,
    }

    try:
        result = run_schema_review_agent(payload)
    except SchemaReviewAgentError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return result


@app.post("/agents/review-aspects-approval", tags=["Agents"])
async def review_aspects_approval(body: ReviewAspectsApprovalRequest):
    """
    Invoke the Review Aspect Approval Agent directly (no DB writes).

    Useful for debugging. Prefer POST /reviews/structure for the full
    approval loop that registers approved keys into parameter_keys and
    inserts validated associations into parameter_review_aspect_mapping.
    """
    if _supabase_client is None:
        raise HTTPException(status_code=500, detail="Database not configured.")

    try:
        ctx = await get_context(_supabase_client)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    payload = {
        "proposed_aspects": body.proposed_aspects,
        "existing_definitions": ctx.parameter_registry,
        "parameter_registry": ctx.parameter_registry,
        "existing_mappings": load_existing_mappings(_supabase_client),
        "service_type": body.service_type,
    }

    try:
        result = run_review_aspects_approval_agent(payload)
    except ReviewAspectsApprovalAgentError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return result


@app.post("/agents/context-aware-weights", tags=["Agents"])
async def generate_context_aware_weights(body: ContextAwareWeightsRequest):
    """
    Invoke the Context-Aware Weight Generation Agent.

    Expects the latest structured request + matching_roles (from refinement
    after step-2) and the draft chatHistory. Review aspect counts are loaded
    from the cached agent_context document (not queried per request).
    """
    if _supabase_client is None:
        raise HTTPException(status_code=500, detail="Database not configured.")

    try:
        ctx = await get_context(_supabase_client)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    payload = {
        "updated_request": body.updated_request,
        "matching_roles": body.matching_roles,
        "conversation_history": [
            {"role": msg.role, "text": msg.text} for msg in body.chat_history
        ],
        "review_aspect_counts": ctx.review_aspect_counts,
    }

    try:
        result = run_context_aware_weight_generation_agent(payload)
    except ContextAwareWeightGenerationAgentError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return result


@app.get("/admin/context/refresh", tags=["Admin"])
async def manual_refresh():
    """
    Manually trigger a context refresh.

    Regenerates both documents from the current database records and upserts
    them if the content has changed.  Useful after schema changes or to
    recover from a corrupted/missing context.
    """
    if _supabase_client is None:
        raise HTTPException(status_code=500, detail="Database not configured.")

    try:
        await refresh_context(_supabase_client)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Context refresh failed: {exc}",
        ) from exc

    return {"status": "ok", "message": "Agent context refreshed successfully."}


@app.get("/admin/context/status", tags=["Admin"])
async def context_status():
    """
    Return the current cached context versions.
    """
    if _supabase_client is None:
        raise HTTPException(status_code=500, detail="Database not configured.")

    try:
        ctx = await get_context(_supabase_client)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return {
        "parameter_registry_version": ctx.parameter_registry_version,
        "service_taxonomy_version": ctx.service_taxonomy_version,
        "service_taxonomy_with_skills_version": (
            ctx.service_taxonomy_with_skills_version
        ),
        "provider_capabilities_taxonomy_version": (
            ctx.provider_capabilities_taxonomy_version
        ),
        "review_aspect_counts_version": ctx.review_aspect_counts_version,
    }

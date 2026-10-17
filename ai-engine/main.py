"""
AI Engine — FastAPI Application

Exposes:
  GET  /                            — health check
  POST /agents/refine               — invoke Request Refinement Agent
  POST /agents/schema-review        — invoke Schema Review Agent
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
from pydantic import BaseModel

from agents.refinement_agent import RefinementAgentError, run_refinement_agent
from agents.schema_review_agent import SchemaReviewAgentError, run_schema_review_agent
from context.manager import get_context, load_on_startup, refresh_context
from context.scheduler import start_scheduler, stop_scheduler
from workflow.errors import ClientStateError, WorkflowError
from workflow.orchestrator import handle_refinement_request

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
    }

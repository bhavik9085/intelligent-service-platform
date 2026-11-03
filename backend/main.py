import pathlib
import sys

from datetime import datetime, timedelta, time, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from models import (
    BUDGET_LEVELS,
    BookingResponse,
    ClarificationQuestion,
    ConfirmServiceRequestBody,
    ConfirmServiceRequestResponse,
    CustomerAuthBody,
    CustomerProfileBody,
    CustomerProfileResponse,
    CustomerRequestBody,
    CustomerSessionResponse,
    MatchingCandidatesResponse,
    MatchingRunBody,
    ProviderAuthBody,
    ProviderAvailabilityBody,
    ProviderAvailabilitySlotResponse,
    ProviderCapabilitiesBody,
    ProviderExperienceConfirmBody,
    ProviderPresenceStatusResponse,
    ProviderProfileBasicsBody,
    ProviderProfileResponse,
    ProviderReviewBody,
    ProviderReviewResponse,
    ProviderSessionResponse,
    ProviderUnavailabilityBody,
    ProviderUnavailabilityResponse,
    PublicProviderProfileResponse,
    PublicProviderReviewSummary,
    ServiceRequestCreate,
    ServiceRequestRefineSubmit,
    ServiceRequestRefinementResponse,
    StartBookingBody,
)
from database import create_auth_client, supabase
from typing import Any, Dict, List, Literal, Optional
from uuid import uuid4
from supabase_auth.errors import AuthApiError

_AI_ENGINE_DIR = pathlib.Path(__file__).resolve().parent.parent / "ai-engine"
if str(_AI_ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(_AI_ENGINE_DIR))

app = FastAPI(title="Intelligent Service Platform Backend")

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # For development; adjust for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def read_root():
    return {"message": "Welcome to Intelligent Service Platform API"}


def _auth_http_error(exc: AuthApiError) -> HTTPException:
    status = getattr(exc, "status", None) or getattr(exc, "status_code", None) or 400
    try:
        status_code = int(status)
    except (TypeError, ValueError):
        status_code = 400
    if status_code < 400 or status_code > 599:
        status_code = 400
    return HTTPException(status_code=status_code, detail=str(exc))


def _ensure_provider_row(user_id: str) -> None:
    """Create or validate the application users row for a provider account."""
    existing = (
        supabase.table("users")
        .select("id, role")
        .eq("id", user_id)
        .limit(1)
        .execute()
    )
    if existing.data:
        role = existing.data[0].get("role")
        if role != "provider":
            raise HTTPException(
                status_code=403,
                detail="This account is registered with a different role.",
            )
        return

    supabase.table("users").insert({"id": user_id, "role": "provider"}).execute()


def _provider_session_response(
    *,
    user_id: str,
    email: str,
    session,
    message: Optional[str] = None,
) -> ProviderSessionResponse:
    return ProviderSessionResponse(
        user_id=user_id,
        email=email,
        role="provider",
        access_token=getattr(session, "access_token", None) if session else None,
        refresh_token=getattr(session, "refresh_token", None) if session else None,
        expires_at=getattr(session, "expires_at", None) if session else None,
        message=message,
    )


@app.post("/auth/provider/signup", response_model=ProviderSessionResponse)
def provider_signup(body: ProviderAuthBody):
    """Create a service-provider account with Supabase email/password auth."""
    if not supabase:
        raise HTTPException(status_code=500, detail="Database not configured")

    # Use a throwaway client so the user session is not attached to `supabase`.
    auth_client = create_auth_client()
    try:
        result = auth_client.auth.sign_up(
            {"email": body.email, "password": body.password}
        )
    except AuthApiError as exc:
        raise _auth_http_error(exc) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    user = result.user
    if user is None or not user.id:
        raise HTTPException(status_code=400, detail="Signup failed")

    try:
        _ensure_provider_row(user.id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Account created but provider profile setup failed: {exc}",
        ) from exc

    message = None
    if result.session is None:
        message = "Account created. Check your email to confirm before signing in."

    return _provider_session_response(
        user_id=user.id,
        email=user.email or body.email,
        session=result.session,
        message=message,
    )


@app.post("/auth/provider/login", response_model=ProviderSessionResponse)
def provider_login(body: ProviderAuthBody):
    """Sign in a service provider with Supabase email/password auth."""
    if not supabase:
        raise HTTPException(status_code=500, detail="Database not configured")

    # Use a throwaway client so the user session is not attached to `supabase`.
    auth_client = create_auth_client()
    try:
        result = auth_client.auth.sign_in_with_password(
            {"email": body.email, "password": body.password}
        )
    except AuthApiError as exc:
        raise _auth_http_error(exc) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    user = result.user
    if user is None or not user.id:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    try:
        _ensure_provider_row(user.id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Signed in but provider profile setup failed: {exc}",
        ) from exc

    return _provider_session_response(
        user_id=user.id,
        email=user.email or body.email,
        session=result.session,
    )


def _require_bearer_user(authorization: Optional[str] = Header(default=None)):
    """Validate the provider access token and return the Supabase auth user."""
    if not supabase:
        raise HTTPException(status_code=500, detail="Database not configured")
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")

    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Missing access token")

    try:
        result = supabase.auth.get_user(token)
    except AuthApiError as exc:
        raise _auth_http_error(exc) from exc
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired session") from exc

    user = getattr(result, "user", None)
    if user is None or not getattr(user, "id", None):
        raise HTTPException(status_code=401, detail="Invalid or expired session")

    _ensure_provider_row(user.id)
    return user


def _ensure_customer_row(user_id: str) -> None:
    """Create or validate the application users row for a customer account."""
    existing = (
        supabase.table("users")
        .select("id, role")
        .eq("id", user_id)
        .limit(1)
        .execute()
    )
    if existing.data:
        role = existing.data[0].get("role")
        if role != "customer":
            raise HTTPException(
                status_code=403,
                detail="This account is registered with a different role.",
            )
        return

    supabase.table("users").insert({"id": user_id, "role": "customer"}).execute()


def _customer_session_response(
    *,
    user_id: str,
    email: str,
    session,
    message: Optional[str] = None,
) -> CustomerSessionResponse:
    return CustomerSessionResponse(
        user_id=user_id,
        email=email,
        role="customer",
        access_token=getattr(session, "access_token", None) if session else None,
        refresh_token=getattr(session, "refresh_token", None) if session else None,
        expires_at=getattr(session, "expires_at", None) if session else None,
        message=message,
    )


@app.post("/auth/customer/signup", response_model=CustomerSessionResponse)
def customer_signup(body: CustomerAuthBody):
    """Create a customer account with Supabase email/password auth."""
    if not supabase:
        raise HTTPException(status_code=500, detail="Database not configured")

    auth_client = create_auth_client()
    try:
        result = auth_client.auth.sign_up(
            {"email": body.email, "password": body.password}
        )
    except AuthApiError as exc:
        raise _auth_http_error(exc) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    user = result.user
    if user is None or not user.id:
        raise HTTPException(status_code=400, detail="Signup failed")

    try:
        _ensure_customer_row(user.id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Account created but customer profile setup failed: {exc}",
        ) from exc

    message = None
    if result.session is None:
        message = "Account created. Check your email to confirm before signing in."

    return _customer_session_response(
        user_id=user.id,
        email=user.email or body.email,
        session=result.session,
        message=message,
    )


@app.post("/auth/customer/login", response_model=CustomerSessionResponse)
def customer_login(body: CustomerAuthBody):
    """Sign in a customer with Supabase email/password auth."""
    if not supabase:
        raise HTTPException(status_code=500, detail="Database not configured")

    auth_client = create_auth_client()
    try:
        result = auth_client.auth.sign_in_with_password(
            {"email": body.email, "password": body.password}
        )
    except AuthApiError as exc:
        raise _auth_http_error(exc) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    user = result.user
    if user is None or not user.id:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    try:
        _ensure_customer_row(user.id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Signed in but customer profile setup failed: {exc}",
        ) from exc

    return _customer_session_response(
        user_id=user.id,
        email=user.email or body.email,
        session=result.session,
    )


def _require_customer_user(authorization: Optional[str] = Header(default=None)):
    """Validate the customer access token and return the Supabase auth user."""
    if not supabase:
        raise HTTPException(status_code=500, detail="Database not configured")
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")

    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Missing access token")

    try:
        result = supabase.auth.get_user(token)
    except AuthApiError as exc:
        raise _auth_http_error(exc) from exc
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired session") from exc

    user = getattr(result, "user", None)
    if user is None or not getattr(user, "id", None):
        raise HTTPException(status_code=401, detail="Invalid or expired session")

    _ensure_customer_row(user.id)
    return user


def _customer_profile_row_to_response(row: Dict[str, Any]) -> CustomerProfileResponse:
    return CustomerProfileResponse(
        user_id=str(row["user_id"]),
        name=row.get("name"),
        bio=row.get("bio"),
        lat=row.get("lat"),
        lon=row.get("lon"),
        created_at=str(row["created_at"]) if row.get("created_at") is not None else None,
        updated_at=str(row["updated_at"]) if row.get("updated_at") is not None else None,
    )


def _fetch_customer_profile(user_id: str) -> Optional[Dict[str, Any]]:
    response = (
        supabase.table("customer_profiles")
        .select("*")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    if not response.data:
        return None
    return response.data[0]


@app.get("/customers/me/profile", response_model=CustomerProfileResponse)
def get_my_customer_profile(user=Depends(_require_customer_user)):
    """Return the signed-in customer's profile, or 404 if not created yet."""
    row = _fetch_customer_profile(user.id)
    if row is None:
        raise HTTPException(status_code=404, detail="Customer profile not found")
    return _customer_profile_row_to_response(row)


@app.post("/customers/me/profile", response_model=CustomerProfileResponse)
def save_customer_profile(
    body: CustomerProfileBody,
    user=Depends(_require_customer_user),
):
    """Create or update the customer's name, bio, and location."""
    now = datetime.now(timezone.utc).isoformat()
    payload: Dict[str, Any] = {
        "user_id": user.id,
        "name": body.name,
        "bio": body.bio,
        "lat": body.lat,
        "lon": body.lon,
        "updated_at": now,
    }

    existing = _fetch_customer_profile(user.id)
    try:
        if existing is None:
            result = supabase.table("customer_profiles").insert(payload).execute()
        else:
            result = (
                supabase.table("customer_profiles")
                .update(payload)
                .eq("user_id", user.id)
                .execute()
            )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if not result.data:
        raise HTTPException(status_code=500, detail="Failed to save customer profile")
    return _customer_profile_row_to_response(result.data[0])


def _normalize_preferred_budget_levels(raw: Any) -> Optional[List[str]]:
    """Normalize provider preferred_budget_levels to budget parameter values."""
    if raw is None:
        return None
    if isinstance(raw, str):
        values = [part.strip() for part in raw.strip("{}").split(",") if part.strip()]
    elif isinstance(raw, (list, tuple, set)):
        values = list(raw)
    else:
        return None

    allowed = set(BUDGET_LEVELS)
    seen: set[str] = set()
    for item in values:
        level = str(item or "").strip().lower()
        if level in allowed:
            seen.add(level)
    if not seen:
        return None
    return [level for level in BUDGET_LEVELS if level in seen]


def _profile_row_to_response(
    row: Dict[str, Any],
    experience: Optional[List[Dict[str, Any]]] = None,
    availability: Optional[List[ProviderAvailabilitySlotResponse]] = None,
) -> ProviderProfileResponse:
    radius = row.get("service_radius_km")
    profile_id = str(row["id"])
    if experience is None:
        experience = _load_experience_from_capabilities(profile_id)
    if availability is None:
        availability = _load_provider_availability(profile_id)
    return ProviderProfileResponse(
        id=profile_id,
        user_id=str(row["user_id"]),
        full_name=row["full_name"],
        bio=row.get("bio"),
        latitude=row.get("latitude"),
        longitude=row.get("longitude"),
        service_radius_km=float(radius) if radius is not None else None,
        service_delivery_preference=row.get("service_delivery_preference"),
        preferred_budget_levels=_normalize_preferred_budget_levels(
            row.get("preferred_budget_levels")
        ),
        experience_data=experience if experience else None,
        availability=availability if availability else None,
        is_active=bool(row.get("is_active", False)),
        created_at=str(row["created_at"]) if row.get("created_at") is not None else None,
        updated_at=str(row["updated_at"]) if row.get("updated_at") is not None else None,
    )


def _fetch_provider_profile(user_id: str) -> Optional[Dict[str, Any]]:
    response = (
        supabase.table("provider_profiles")
        .select("*")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    if not response.data:
        return None
    return response.data[0]


def _taxonomy_parents(snapshot, node) -> tuple[Optional[str], Optional[str]]:
    """Return (category_slug, subcategory_slug) for a service_type node."""
    category = None
    subcategory = None
    parent = snapshot.taxonomy_by_id.get(node.parent_id) if node.parent_id else None
    if parent and parent.entry_type == "subcategory":
        subcategory = parent.slug
        grand = (
            snapshot.taxonomy_by_id.get(parent.parent_id) if parent.parent_id else None
        )
        if grand and grand.entry_type == "category":
            category = grand.slug
    elif parent and parent.entry_type == "category":
        category = parent.slug
    return category, subcategory


def _load_experience_from_capabilities(
    profile_id: str,
) -> List[Dict[str, Any]]:
    """Rebuild the agent-shaped experience list from provider_capabilities rows."""
    try:
        response = (
            supabase.table("provider_capabilities")
            .select(
                "service_type_id, skill_name, years_experience, experience_description"
            )
            .eq("provider_id", profile_id)
            .execute()
        )
    except Exception:
        return []

    rows = response.data or []
    if not rows:
        return []

    from workflow.snapshot import load_snapshot  # type: ignore[import-not-found]

    snapshot = load_snapshot(supabase)
    by_service: Dict[str, Dict[str, Any]] = {}

    for row in rows:
        service_type_id = str(row.get("service_type_id") or "")
        node = snapshot.taxonomy_by_id.get(service_type_id)
        if node is None:
            continue
        entry = by_service.get(service_type_id)
        if entry is None:
            category, subcategory = _taxonomy_parents(snapshot, node)
            entry = {
                "category": category,
                "subcategory": subcategory,
                "service_type": node.slug,
                "overall_years_experience": None,
                "experience_description": row.get("experience_description"),
                "skills": [],
            }
            by_service[service_type_id] = entry
        elif not entry.get("experience_description") and row.get(
            "experience_description"
        ):
            entry["experience_description"] = row.get("experience_description")

        years = row.get("years_experience")
        entry["skills"].append(
            {
                "skill_name": row.get("skill_name"),
                "years_experience": float(years) if years is not None else None,
            }
        )

    return list(by_service.values())


def _persist_provider_capabilities(
    *,
    profile_id: str,
    experience: List[Dict[str, Any]],
) -> None:
    """
    Replace all capability rows for a provider profile.

    provider_capabilities.provider_id references provider_profiles.id
    (not auth user id). service_type_id references service_taxonomy.id.
    """
    from workflow.snapshot import load_snapshot  # type: ignore[import-not-found]

    snapshot = load_snapshot(supabase)
    now = datetime.now(timezone.utc).isoformat()
    rows: List[Dict[str, Any]] = []

    for entry in experience:
        service_slug = str(entry.get("service_type") or "").strip()
        node = snapshot.get_taxonomy(slug=service_slug, name=service_slug)
        if node is None or node.entry_type != "service_type":
            raise HTTPException(
                status_code=400,
                detail=f"Unknown service_type '{service_slug}'.",
            )

        skills = entry.get("skills") or []
        if not skills:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"service_type '{service_slug}' has no skills to save. "
                    "Each confirmed service needs at least one skill."
                ),
            )

        description = entry.get("experience_description")
        for skill in skills:
            skill_name = str(skill.get("skill_name") or "").strip()
            if not skill_name:
                raise HTTPException(
                    status_code=400,
                    detail=f"Missing skill_name under service_type '{service_slug}'.",
                )
            years = skill.get("years_experience")
            rows.append(
                {
                    "provider_id": profile_id,
                    "service_type_id": node.id,
                    "skill_name": skill_name,
                    "years_experience": years,
                    "experience_description": description,
                    "updated_at": now,
                }
            )

    supabase.table("provider_capabilities").delete().eq(
        "provider_id", profile_id
    ).execute()

    if rows:
        insert = supabase.table("provider_capabilities").insert(rows).execute()
        if not insert.data:
            raise HTTPException(
                status_code=500,
                detail="Failed to insert provider capabilities.",
            )


def _normalize_time_value(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return "00:00:00"
    # Postgres/PostgREST may return HH:MM:SS or HH:MM:SS.microseconds
    if "." in text:
        text = text.split(".", 1)[0]
    parts = text.split(":")
    if len(parts) == 2:
        return f"{int(parts[0]):02d}:{int(parts[1]):02d}:00"
    if len(parts) >= 3:
        return f"{int(parts[0]):02d}:{int(parts[1]):02d}:{int(parts[2]):02d}"
    return text


def _load_provider_availability(
    profile_id: str,
) -> List[ProviderAvailabilitySlotResponse]:
    try:
        response = (
            supabase.table("provider_availability")
            .select(
                "day_of_week, start_time, end_time, timezone, is_available"
            )
            .eq("provider_id", profile_id)
            .order("day_of_week")
            .execute()
        )
    except Exception:
        return []

    slots: List[ProviderAvailabilitySlotResponse] = []
    for row in response.data or []:
        slots.append(
            ProviderAvailabilitySlotResponse(
                day_of_week=int(row["day_of_week"]),
                start_time=_normalize_time_value(row.get("start_time")),
                end_time=_normalize_time_value(row.get("end_time")),
                is_available=bool(row.get("is_available", True)),
                timezone=str(row.get("timezone") or ""),
            )
        )
    return slots


def _persist_provider_availability(
    *,
    profile_id: str,
    tz_name: str,
    slots: List[Any],
) -> List[ProviderAvailabilitySlotResponse]:
    now = datetime.now(timezone.utc).isoformat()
    rows: List[Dict[str, Any]] = []
    for slot in slots:
        rows.append(
            {
                "provider_id": profile_id,
                "day_of_week": slot.day_of_week,
                "start_time": slot.start_time,
                "end_time": slot.end_time,
                "timezone": tz_name,
                "is_available": slot.is_available,
                "updated_at": now,
            }
        )

    supabase.table("provider_availability").delete().eq(
        "provider_id", profile_id
    ).execute()

    insert = supabase.table("provider_availability").insert(rows).execute()
    if not insert.data:
        raise HTTPException(
            status_code=500,
            detail="Failed to insert provider availability.",
        )

    return [
        ProviderAvailabilitySlotResponse(
            day_of_week=int(row["day_of_week"]),
            start_time=_normalize_time_value(row.get("start_time")),
            end_time=_normalize_time_value(row.get("end_time")),
            is_available=bool(row.get("is_available", True)),
            timezone=str(row.get("timezone") or tz_name),
        )
        for row in insert.data
    ]


@app.get("/providers/me/profile", response_model=ProviderProfileResponse)
def get_my_provider_profile(user=Depends(_require_bearer_user)):
    """Return the signed-in provider's profile, or 404 if not created yet."""
    row = _fetch_provider_profile(user.id)
    if row is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")
    return _profile_row_to_response(row)


@app.post("/providers/me/profile/basics", response_model=ProviderProfileResponse)
def save_provider_profile_basics(
    body: ProviderProfileBasicsBody,
    user=Depends(_require_bearer_user),
):
    """
    Step 1 of provider profile creation / update.

    Saves name, bio, delivery preference, and location fields when required.
    Profile stays inactive until later onboarding steps complete.
    """
    now = datetime.now(timezone.utc).isoformat()
    payload: Dict[str, Any] = {
        "user_id": user.id,
        "full_name": body.full_name,
        "bio": body.bio,
        "service_delivery_preference": body.service_delivery_preference,
        "preferred_budget_levels": list(body.preferred_budget_levels),
        "latitude": body.latitude,
        "longitude": body.longitude,
        "service_radius_km": body.service_radius_km,
        "updated_at": now,
    }

    existing = _fetch_provider_profile(user.id)
    try:
        if existing is None:
            payload["is_active"] = False
            result = supabase.table("provider_profiles").insert(payload).execute()
        else:
            result = (
                supabase.table("provider_profiles")
                .update(payload)
                .eq("user_id", user.id)
                .execute()
            )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if not result.data:
        raise HTTPException(status_code=500, detail="Failed to save provider profile")
    return _profile_row_to_response(result.data[0])


@app.post("/providers/me/capabilities")
async def provider_capabilities(
    body: ProviderCapabilitiesBody,
    user=Depends(_require_bearer_user),
):
    """
    Step 2: extract structured provider experience from free text.

    Multi-turn — send previous_response on follow-up messages.
    Handles taxonomy / skill approval internally before returning.
    """
    profile = _fetch_provider_profile(user.id)
    if profile is None:
        raise HTTPException(
            status_code=400,
            detail="Create your basic provider profile before adding experience.",
        )

    from workflow.capabilities_orchestrator import (  # type: ignore[import-not-found]
        handle_provider_capabilities_request,
    )
    from workflow.errors import ClientStateError, WorkflowError  # type: ignore[import-not-found]

    try:
        return await handle_provider_capabilities_request(
            supabase,
            provider_message=body.provider_message,
            previous_response=body.previous_response,
        )
    except ClientStateError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except WorkflowError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@app.post("/providers/me/experience/confirm", response_model=ProviderProfileResponse)
def confirm_provider_experience(
    body: ProviderExperienceConfirmBody,
    user=Depends(_require_bearer_user),
):
    """
    Persist provider-confirmed experience after ready_for_review.

    Re-validates every service type and skill against the approved taxonomy,
    then writes one row per skill into provider_capabilities
    (provider_id = provider_profiles.id, service_type_id = service_taxonomy.id).
    """
    profile = _fetch_provider_profile(user.id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")

    from workflow.capabilities_orchestrator import (  # type: ignore[import-not-found]
        validate_experience_for_save,
    )
    from workflow.errors import ClientStateError, WorkflowError  # type: ignore[import-not-found]
    from workflow.capabilities_validator import (  # type: ignore[import-not-found]
        CapabilitiesValidationError,
    )

    try:
        cleaned = validate_experience_for_save(supabase, body.experience)
    except ClientStateError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except CapabilitiesValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except WorkflowError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    try:
        _persist_provider_capabilities(
            profile_id=str(profile["id"]),
            experience=cleaned,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    now = datetime.now(timezone.utc).isoformat()
    try:
        result = (
            supabase.table("provider_profiles")
            .update({"updated_at": now})
            .eq("user_id", user.id)
            .execute()
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    row = result.data[0] if result.data else profile
    return _profile_row_to_response(row, experience=cleaned)


@app.post("/providers/me/availability", response_model=ProviderProfileResponse)
def save_provider_availability(
    body: ProviderAvailabilityBody,
    user=Depends(_require_bearer_user),
):
    """
    Step 3: save weekly availability windows for the provider.

    provider_availability.provider_id references provider_profiles.id.
    Completing this step marks the profile as active.
    """
    profile = _fetch_provider_profile(user.id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")

    experience = _load_experience_from_capabilities(str(profile["id"]))
    if not experience:
        raise HTTPException(
            status_code=400,
            detail="Complete experience & skills before setting availability.",
        )

    try:
        availability = _persist_provider_availability(
            profile_id=str(profile["id"]),
            tz_name=body.timezone,
            slots=body.slots,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    now = datetime.now(timezone.utc).isoformat()
    try:
        result = (
            supabase.table("provider_profiles")
            .update({"is_active": True, "updated_at": now})
            .eq("user_id", user.id)
            .execute()
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    row = result.data[0] if result.data else {**profile, "is_active": True}
    return _profile_row_to_response(
        row,
        experience=experience,
        availability=availability,
    )


def _parse_iso_datetime(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def _unavailability_row_to_response(row: Dict[str, Any]) -> ProviderUnavailabilityResponse:
    return ProviderUnavailabilityResponse(
        id=str(row["id"]),
        provider_id=str(row["provider_id"]),
        start_datetime=str(row["start_datetime"]),
        end_datetime=str(row["end_datetime"]),
        timezone=str(row.get("timezone") or ""),
        reason=row.get("reason"),
        created_at=str(row["created_at"]) if row.get("created_at") is not None else None,
    )


def _load_provider_unavailability(
    profile_id: str,
) -> List[ProviderUnavailabilityResponse]:
    try:
        response = (
            supabase.table("provider_unavailability")
            .select(
                "id, provider_id, start_datetime, end_datetime, timezone, reason, created_at"
            )
            .eq("provider_id", profile_id)
            .order("start_datetime")
            .execute()
        )
    except Exception:
        return []
    return [_unavailability_row_to_response(row) for row in (response.data or [])]


def _parse_hhmmss(value: str) -> Optional[time]:
    text = _normalize_time_value(value)
    parts = text.split(":")
    if len(parts) < 2:
        return None
    try:
        hour = int(parts[0])
        minute = int(parts[1])
        second = int(parts[2]) if len(parts) >= 3 else 0
    except ValueError:
        return None
    if not (0 <= hour <= 23 and 0 <= minute <= 59 and 0 <= second <= 59):
        return None
    return time(hour=hour, minute=minute, second=second)


def _resolve_provider_tz(tz_name: str) -> ZoneInfo:
    name = (tz_name or "").strip() or "UTC"
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError:
        return ZoneInfo("UTC")


def _is_within_weekly_availability(
    profile_id: str,
    now_utc: datetime,
) -> tuple[bool, Optional[str]]:
    """
    Return (within_schedule, reason_if_outside).

    day_of_week uses Monday=0 … Sunday=6, matching provider_availability.
    Evaluated in the provider's saved availability timezone.
    """
    slots = _load_provider_availability(profile_id)
    if not slots:
        return False, "No weekly availability set"

    tz = _resolve_provider_tz(slots[0].timezone)
    local_now = now_utc.astimezone(tz)
    day_of_week = local_now.weekday()  # Monday=0 … Sunday=6
    current_time = local_now.timetz().replace(tzinfo=None)

    day_slots = [slot for slot in slots if slot.day_of_week == day_of_week]
    available_slots = [slot for slot in day_slots if slot.is_available]
    if not available_slots:
        return False, "Outside weekly availability"

    for slot in available_slots:
        start = _parse_hhmmss(slot.start_time)
        end = _parse_hhmmss(slot.end_time)
        if start is None or end is None:
            continue
        if start <= current_time < end:
            return True, None

    return False, "Outside weekly availability"


def _compute_provider_presence(
    profile_id: str,
) -> ProviderPresenceStatusResponse:
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    try:
        unavail = (
            supabase.table("provider_unavailability")
            .select("id, reason, start_datetime, end_datetime")
            .eq("provider_id", profile_id)
            .lte("start_datetime", now_iso)
            .gt("end_datetime", now_iso)
            .order("start_datetime")
            .limit(1)
            .execute()
        )
    except Exception:
        unavail = None

    if unavail and unavail.data:
        row = unavail.data[0]
        return ProviderPresenceStatusResponse(
            status="unavailable",
            reason=row.get("reason") or "Blocked period",
            unavailability_id=str(row["id"]),
        )

    # Busy when a booking is actively in progress, or a confirmed booking
    # whose window covers the current time.
    try:
        bookings = (
            supabase.table("service_bookings")
            .select("id, status, start_datetime, end_datetime")
            .eq("provider_id", profile_id)
            .in_("status", ["confirmed", "in_progress"])
            .execute()
        )
    except Exception:
        bookings = None

    for row in (bookings.data if bookings else None) or []:
        status = str(row.get("status") or "")
        if status == "in_progress":
            return ProviderPresenceStatusResponse(
                status="busy",
                booking_id=str(row["id"]),
            )
        start = _parse_iso_datetime(row.get("start_datetime"))
        end = _parse_iso_datetime(row.get("end_datetime"))
        if start is not None and end is not None and start <= now < end:
            return ProviderPresenceStatusResponse(
                status="busy",
                booking_id=str(row["id"]),
            )

    within_schedule, outside_reason = _is_within_weekly_availability(
        profile_id, now
    )
    if not within_schedule:
        return ProviderPresenceStatusResponse(
            status="unavailable",
            reason=outside_reason,
        )

    return ProviderPresenceStatusResponse(status="available")


@app.get(
    "/providers/me/unavailability",
    response_model=List[ProviderUnavailabilityResponse],
)
def list_provider_unavailability(user=Depends(_require_bearer_user)):
    profile = _fetch_provider_profile(user.id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")
    return _load_provider_unavailability(str(profile["id"]))


@app.post(
    "/providers/me/unavailability",
    response_model=ProviderUnavailabilityResponse,
)
def create_provider_unavailability(
    body: ProviderUnavailabilityBody,
    user=Depends(_require_bearer_user),
):
    profile = _fetch_provider_profile(user.id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")

    payload = {
        "provider_id": str(profile["id"]),
        "start_datetime": body.start_datetime.astimezone(timezone.utc).isoformat(),
        "end_datetime": body.end_datetime.astimezone(timezone.utc).isoformat(),
        "timezone": body.timezone,
        "reason": body.reason,
    }
    try:
        result = (
            supabase.table("provider_unavailability").insert(payload).execute()
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if not result.data:
        raise HTTPException(status_code=500, detail="Failed to create unavailability")
    return _unavailability_row_to_response(result.data[0])


@app.put(
    "/providers/me/unavailability/{unavailability_id}",
    response_model=ProviderUnavailabilityResponse,
)
def update_provider_unavailability(
    unavailability_id: str,
    body: ProviderUnavailabilityBody,
    user=Depends(_require_bearer_user),
):
    profile = _fetch_provider_profile(user.id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")

    existing = (
        supabase.table("provider_unavailability")
        .select("id")
        .eq("id", unavailability_id)
        .eq("provider_id", str(profile["id"]))
        .limit(1)
        .execute()
    )
    if not existing.data:
        raise HTTPException(status_code=404, detail="Unavailability period not found")

    payload = {
        "start_datetime": body.start_datetime.astimezone(timezone.utc).isoformat(),
        "end_datetime": body.end_datetime.astimezone(timezone.utc).isoformat(),
        "timezone": body.timezone,
        "reason": body.reason,
    }
    try:
        result = (
            supabase.table("provider_unavailability")
            .update(payload)
            .eq("id", unavailability_id)
            .eq("provider_id", str(profile["id"]))
            .execute()
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if not result.data:
        raise HTTPException(status_code=500, detail="Failed to update unavailability")
    return _unavailability_row_to_response(result.data[0])


@app.delete("/providers/me/unavailability/{unavailability_id}")
def delete_provider_unavailability(
    unavailability_id: str,
    user=Depends(_require_bearer_user),
):
    profile = _fetch_provider_profile(user.id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")

    existing = (
        supabase.table("provider_unavailability")
        .select("id")
        .eq("id", unavailability_id)
        .eq("provider_id", str(profile["id"]))
        .limit(1)
        .execute()
    )
    if not existing.data:
        raise HTTPException(status_code=404, detail="Unavailability period not found")

    try:
        (
            supabase.table("provider_unavailability")
            .delete()
            .eq("id", unavailability_id)
            .eq("provider_id", str(profile["id"]))
            .execute()
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {"ok": True}


@app.get(
    "/providers/me/status",
    response_model=ProviderPresenceStatusResponse,
)
def get_provider_presence_status(user=Depends(_require_bearer_user)):
    """
    Current provider presence priority:
    blocked unavailability period > busy (active job) >
    outside weekly hours > available.
    """
    profile = _fetch_provider_profile(user.id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")
    return _compute_provider_presence(str(profile["id"]))


@app.post("/request")
async def refine_customer_request(body: CustomerRequestBody):
    """
    Complete request-refinement workflow.

    First turn: customer_message only.
    Later turns: customer_message plus the previous validated agent response.
    Conversation state is not written to Supabase.
    """
    if not supabase:
        raise HTTPException(status_code=500, detail="Database not configured")

    from workflow.errors import ClientStateError, WorkflowError  # type: ignore[import-not-found]
    from workflow.orchestrator import handle_refinement_request  # type: ignore[import-not-found]

    try:
        location_payload = (
            body.location.model_dump() if body.location is not None else None
        )
        return await handle_refinement_request(
            supabase,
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

@app.post("/requests/", response_model=ServiceRequestRefinementResponse)
def create_service_request(request: ServiceRequestCreate):
    if not supabase:
        raise HTTPException(status_code=500, detail="Database not configured")
        
    # Insert new service request into Supabase
    try:
        data = {
            "raw_description": request.raw_description,
            "status": "refining"
        }
        if request.customer_id:
            data["customer_id"] = str(request.customer_id)
            
        response = supabase.table("service_requests").insert(data).execute()
        
        if not response.data:
            raise HTTPException(status_code=500, detail="Failed to create request")
            
        request_id = response.data[0]["id"]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
    # Mock LLM analysis
    mock_questions = [
        ClarificationQuestion(id="q1", field="BUDGET", question="What is your budget for this project?"),
        ClarificationQuestion(id="q2", field="TIMING", question="When do you need this completed?")
    ]
    
    mock_collected_info = {
        "SERVICE": "Website and Logo Design",
        "LOCATION": "Remote",
        "MUST_HAVES": "startup-friendly"
    }
    
    return ServiceRequestRefinementResponse(
        request_id=request_id,
        status="refining",
        collected_info=mock_collected_info,
        questions=mock_questions
    )

@app.post("/requests/{request_id}/refine", response_model=ServiceRequestRefinementResponse)
def refine_service_request(request_id: str, submission: ServiceRequestRefineSubmit):
    if not supabase:
        raise HTTPException(status_code=500, detail="Database not configured")
        
    try:
        # In a real flow, we process answers with LLM, and if complete, update status
        # For MVP, let's assume it's now complete and update the DB status
        update_response = supabase.table("service_requests").update({
            "status": "ready_for_evaluation"
        }).eq("id", request_id).execute()
        
        if not update_response.data:
            raise HTTPException(status_code=404, detail="Request not found")
            
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
        
    # Mocking completion of refinement
    mock_collected_info = {
        "SERVICE": "Website and Logo Design",
        "LOCATION": "Remote",
        "MUST_HAVES": "startup-friendly",
        "BUDGET": "Tight (based on answer)",
        "TIMING": "Flexible (based on answer)"
    }
    
    return ServiceRequestRefinementResponse(
        request_id=request_id,
        status="ready_for_evaluation",
        collected_info=mock_collected_info,
        questions=[] # No more questions
    )


@app.post(
    "/requests/confirm",
    response_model=ConfirmServiceRequestResponse,
)
def confirm_service_request(
    body: ConfirmServiceRequestBody,
    user=Depends(_require_customer_user),
):
    """
    Persist a ready_for_review refinement payload into service_requests.

    Chat history stays in the browser localStorage draft; only the structured
    request is written to the database so matching can start by request id.
    """
    if not supabase:
        raise HTTPException(status_code=500, detail="Database not configured")

    from Algorithm.persist_request import persist_confirmed_request

    profile = (
        supabase.table("customer_profiles")
        .select("user_id")
        .eq("user_id", user.id)
        .limit(1)
        .execute()
    )
    if not profile.data:
        raise HTTPException(
            status_code=400,
            detail="Complete your customer profile before finding matches.",
        )

    try:
        row = persist_confirmed_request(
            supabase,
            customer_id=user.id,
            raw_description=body.raw_description,
            previous_response=body.previous_response,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to confirm service request: {exc}",
        ) from exc

    return ConfirmServiceRequestResponse(
        request_id=str(row["id"]),
        status=str(row.get("status") or "ready_for_evaluation"),
        matching_status=str(row.get("matching_status") or "not_started"),
        service_type=row.get("service_type"),
    )


@app.post(
    "/matchings/{service_request_id}/run",
    response_model=MatchingCandidatesResponse,
)
def run_matching(
    service_request_id: str,
    body: MatchingRunBody | None = None,
    user=Depends(_require_customer_user),
):
    """
    Start / continue the matching pipeline for a confirmed service request.

    Currently runs Step 1 (candidate retrieval), Step 2 (eligibility),
    context-aware weights (DB cache or one-time agent call), then Step 3
    suitability scores (skills, experience, reputation, budget, location) for every remaining
    eligible provider.
    """
    if not supabase:
        raise HTTPException(status_code=500, detail="Database not configured")

    owned = (
        supabase.table("service_requests")
        .select("id, customer_id, matching_status")
        .eq("id", service_request_id)
        .limit(1)
        .execute()
    )
    if not owned.data:
        raise HTTPException(status_code=404, detail="Service request not found")
    if str(owned.data[0].get("customer_id") or "") != str(user.id):
        raise HTTPException(
            status_code=403,
            detail="You do not have access to this service request",
        )

    from Algorithm.exceptions import MatchingError
    from Algorithm.pipeline import run_matching_pipeline

    chat_history = list((body.chat_history if body else None) or [])

    try:
        supabase.table("service_requests").update(
            {"matching_status": "pending"}
        ).eq("id", service_request_id).execute()
        result = run_matching_pipeline(
            supabase,
            service_request_id,
            chat_history=chat_history,
        )
    except MatchingError as exc:
        try:
            supabase.table("service_requests").update(
                {"matching_status": "failed"}
            ).eq("id", service_request_id).execute()
        except Exception:
            pass
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except Exception as exc:
        try:
            supabase.table("service_requests").update(
                {"matching_status": "failed"}
            ).eq("id", service_request_id).execute()
        except Exception:
            pass
        raise HTTPException(
            status_code=500,
            detail=f"Matching pipeline failed: {exc}",
        ) from exc

    return MatchingCandidatesResponse(**result)


# ---------------------------------------------------------------------------
# Service bookings: start job + complete flow + customer review
# ---------------------------------------------------------------------------


def _fetch_provider_profile_by_id(profile_id: str) -> Optional[Dict[str, Any]]:
    response = (
        supabase.table("provider_profiles")
        .select("*")
        .eq("id", profile_id)
        .limit(1)
        .execute()
    )
    if not response.data:
        return None
    return response.data[0]


def _fetch_service_request(request_id: str) -> Optional[Dict[str, Any]]:
    response = (
        supabase.table("service_requests")
        .select("*")
        .eq("id", request_id)
        .limit(1)
        .execute()
    )
    if not response.data:
        return None
    return response.data[0]


def _provider_has_active_job(provider_profile_id: str) -> Optional[str]:
    """Return booking id if provider already has an in-progress job."""
    response = (
        supabase.table("service_bookings")
        .select("id")
        .eq("provider_id", provider_profile_id)
        .eq("status", "in_progress")
        .limit(1)
        .execute()
    )
    if not response.data:
        return None
    return str(response.data[0]["id"])


def _request_has_active_booking(request_id: str) -> Optional[str]:
    response = (
        supabase.table("service_bookings")
        .select("id")
        .eq("request_id", request_id)
        .in_(
            "status",
            [
                "pending",
                "confirmed",
                "in_progress",
                "awaiting_customer_confirmation",
            ],
        )
        .limit(1)
        .execute()
    )
    if not response.data:
        return None
    return str(response.data[0]["id"])


@app.get(
    "/providers/{provider_id}/public",
    response_model=PublicProviderProfileResponse,
)
def get_public_provider_profile(
    provider_id: str,
    user=Depends(_require_customer_user),
):
    """Customer-facing provider profile for match selection / start job."""
    _ = user
    profile = _fetch_provider_profile_by_id(provider_id)
    if profile is None or not bool(profile.get("is_active", False)):
        raise HTTPException(status_code=404, detail="Provider not found")

    profile_id = str(profile["id"])
    experience = _load_experience_from_capabilities(profile_id)
    availability = _load_provider_availability(profile_id)
    presence = _compute_provider_presence(profile_id)

    average_rating: Optional[float] = None
    total_reviews = 0
    try:
        reputation = (
            supabase.table("provider_reputation")
            .select("average_rating, total_reviews")
            .eq("provider_id", profile_id)
            .limit(1)
            .execute()
        )
        if reputation.data:
            average_rating = (
                float(reputation.data[0]["average_rating"])
                if reputation.data[0].get("average_rating") is not None
                else None
            )
            total_reviews = int(reputation.data[0].get("total_reviews") or 0)
    except Exception:
        pass

    recent_reviews: List[PublicProviderReviewSummary] = []
    try:
        reviews = (
            supabase.table("provider_reviews")
            .select("id, rating, review_text, created_at")
            .eq("provider_id", profile_id)
            .order("created_at", desc=True)
            .limit(5)
            .execute()
        )
        for row in reviews.data or []:
            recent_reviews.append(
                PublicProviderReviewSummary(
                    id=str(row["id"]),
                    rating=int(row["rating"]),
                    review_text=row.get("review_text"),
                    created_at=str(row["created_at"])
                    if row.get("created_at") is not None
                    else None,
                )
            )
    except Exception:
        recent_reviews = []

    radius = profile.get("service_radius_km")
    return PublicProviderProfileResponse(
        id=profile_id,
        full_name=profile["full_name"],
        bio=profile.get("bio"),
        latitude=profile.get("latitude"),
        longitude=profile.get("longitude"),
        service_radius_km=float(radius) if radius is not None else None,
        service_delivery_preference=profile.get("service_delivery_preference"),
        preferred_budget_levels=_normalize_preferred_budget_levels(
            profile.get("preferred_budget_levels")
        ),
        experience_data=experience if experience else None,
        availability=availability if availability else None,
        is_active=bool(profile.get("is_active", False)),
        presence=presence,
        average_rating=average_rating,
        total_reviews=total_reviews,
        recent_reviews=recent_reviews,
        created_at=str(profile["created_at"])
        if profile.get("created_at") is not None
        else None,
        updated_at=str(profile["updated_at"])
        if profile.get("updated_at") is not None
        else None,
    )


@app.post(
    "/customers/me/bookings",
    response_model=BookingResponse,
)
def start_customer_booking(
    body: StartBookingBody,
    user=Depends(_require_customer_user),
):
    """
    Customer starts a job with a matched provider.

    Creates a service_bookings row with status ``in_progress``, which makes the
    provider busy until they mark the job complete.
    """
    request_row = _fetch_service_request(body.request_id)
    if request_row is None:
        raise HTTPException(status_code=404, detail="Service request not found")
    if str(request_row.get("customer_id") or "") != str(user.id):
        raise HTTPException(status_code=403, detail="Not your service request")

    provider = _fetch_provider_profile_by_id(body.provider_id)
    if provider is None or not bool(provider.get("is_active", False)):
        raise HTTPException(status_code=404, detail="Provider not found")

    existing_request_booking = _request_has_active_booking(body.request_id)
    if existing_request_booking:
        raise HTTPException(
            status_code=409,
            detail=(
                "This request already has an active booking. "
                f"Booking id: {existing_request_booking}"
            ),
        )

    busy_booking = _provider_has_active_job(body.provider_id)
    if busy_booking:
        raise HTTPException(
            status_code=409,
            detail="This provider is currently busy with another job",
        )

    presence = _compute_provider_presence(body.provider_id)
    if presence.status == "busy":
        raise HTTPException(
            status_code=409,
            detail="This provider is currently busy",
        )

    now = datetime.now(timezone.utc)
    end = now + timedelta(hours=float(body.duration_hours))
    payload = {
        "provider_id": body.provider_id,
        "request_id": body.request_id,
        "customer_id": user.id,
        "start_datetime": now.isoformat(),
        "end_datetime": end.isoformat(),
        "status": "in_progress",
    }

    try:
        result = supabase.table("service_bookings").insert(payload).execute()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if not result.data:
        raise HTTPException(status_code=500, detail="Failed to start booking")

    try:
        supabase.table("service_requests").update(
            {
                "status": "in_progress",
                "updated_at": now.isoformat(),
            }
        ).eq("id", body.request_id).execute()
    except Exception:
        # Booking is the source of truth; request status sync is best-effort.
        pass

    return _booking_to_response(result.data[0], viewer="customer")


def _fetch_booking(booking_id: str) -> Optional[Dict[str, Any]]:
    response = (
        supabase.table("service_bookings")
        .select("*")
        .eq("id", booking_id)
        .limit(1)
        .execute()
    )
    if not response.data:
        return None
    return response.data[0]


def _fetch_booking_review(booking_id: str) -> Optional[Dict[str, Any]]:
    response = (
        supabase.table("provider_reviews")
        .select("*")
        .eq("booking_id", booking_id)
        .limit(1)
        .execute()
    )
    if not response.data:
        return None
    return response.data[0]


def _booking_has_review(booking_id: str) -> bool:
    return _fetch_booking_review(booking_id) is not None


def _count_review_aspects(review_id: str) -> int:
    try:
        response = (
            supabase.table("provider_review_aspects")
            .select("id")
            .eq("review_id", review_id)
            .execute()
        )
    except Exception:
        return 0
    return len(response.data or [])


def _lookup_request_service_type(request_id: str) -> Optional[str]:
    try:
        response = (
            supabase.table("service_requests")
            .select("service_type")
            .eq("id", request_id)
            .limit(1)
            .execute()
        )
    except Exception:
        return None
    if not response.data:
        return None
    raw_type = response.data[0].get("service_type")
    if isinstance(raw_type, str) and raw_type.strip():
        return raw_type.strip()
    return None


async def _structure_existing_review(
    *,
    review_row: Dict[str, Any],
    booking: Dict[str, Any],
) -> ProviderReviewResponse:
    """Re-run review structuring for an already-saved provider_reviews row."""
    from workflow.errors import (  # type: ignore[import-not-found]
        ClientStateError,
        WorkflowError,
    )
    from workflow.review_structuring_orchestrator import (  # type: ignore[import-not-found]
        handle_review_structuring_request,
    )

    review_id = str(review_row["id"])
    provider_profile_id = str(booking["provider_id"])
    review_text = str(review_row.get("review_text") or "").strip()
    if not review_text:
        raise HTTPException(
            status_code=400,
            detail="This review has no text to structure. Submit a new review with text.",
        )

    rating = review_row.get("rating")
    try:
        rating_value = int(rating) if rating is not None else None
    except (TypeError, ValueError):
        rating_value = None

    service_type = _lookup_request_service_type(str(booking["request_id"]))
    structuring_status: Optional[str] = None
    structuring_detail: Any = None

    try:
        structuring_detail = await handle_review_structuring_request(
            supabase,
            review_text=review_text,
            review_id=review_id,
            provider_id=provider_profile_id,
            rating=rating_value,
            service_type=service_type,
        )
        structuring_status = str(
            (structuring_detail or {}).get("status") or "success"
        )
    except ClientStateError as exc:
        structuring_status = "client_error"
        structuring_detail = {"detail": str(exc)}
    except WorkflowError as exc:
        structuring_status = "workflow_error"
        structuring_detail = {"detail": str(exc)}
    except Exception as exc:
        structuring_status = "error"
        structuring_detail = {"detail": str(exc)}

    return ProviderReviewResponse(
        id=review_id,
        provider_id=provider_profile_id,
        customer_user_id=str(review_row["customer_user_id"])
        if review_row.get("customer_user_id")
        else None,
        booking_id=str(booking["id"]),
        rating=int(review_row["rating"]),
        review_text=review_row.get("review_text"),
        created_at=str(review_row["created_at"])
        if review_row.get("created_at")
        else None,
        structuring_status=structuring_status,
        structuring_detail=structuring_detail,
    )


def _lookup_provider_name(provider_profile_id: str) -> Optional[str]:
    response = (
        supabase.table("provider_profiles")
        .select("full_name")
        .eq("id", provider_profile_id)
        .limit(1)
        .execute()
    )
    if not response.data:
        return None
    return response.data[0].get("full_name")


def _lookup_customer_name(customer_user_id: str) -> Optional[str]:
    response = (
        supabase.table("customer_profiles")
        .select("name")
        .eq("user_id", customer_user_id)
        .limit(1)
        .execute()
    )
    if not response.data:
        return None
    return response.data[0].get("name")


def _lookup_request_description(request_id: str) -> Optional[str]:
    response = (
        supabase.table("service_requests")
        .select("raw_description")
        .eq("id", request_id)
        .limit(1)
        .execute()
    )
    if not response.data:
        return None
    return response.data[0].get("raw_description")


def _booking_to_response(
    row: Dict[str, Any],
    *,
    viewer: Literal["provider", "customer"],
) -> BookingResponse:
    booking_id = str(row["id"])
    status = str(row.get("status") or "pending")
    review_row = (
        _fetch_booking_review(booking_id) if status == "completed" else None
    )
    has_review = review_row is not None
    review_id = str(review_row["id"]) if review_row else None
    aspect_count = _count_review_aspects(review_id) if review_id else 0
    can_retry = (
        viewer == "customer"
        and has_review
        and aspect_count == 0
        and bool(str((review_row or {}).get("review_text") or "").strip())
    )
    return BookingResponse(
        id=booking_id,
        provider_id=str(row["provider_id"]),
        provider_name=_lookup_provider_name(str(row["provider_id"])),
        customer_id=str(row["customer_id"]),
        customer_name=_lookup_customer_name(str(row["customer_id"])),
        request_id=str(row["request_id"]),
        request_description=_lookup_request_description(str(row["request_id"])),
        start_datetime=str(row["start_datetime"]) if row.get("start_datetime") else None,
        end_datetime=str(row["end_datetime"]) if row.get("end_datetime") else None,
        status=status,  # type: ignore[arg-type]
        created_at=str(row["created_at"]) if row.get("created_at") else None,
        can_provider_complete=viewer == "provider" and status == "in_progress",
        can_customer_complete=(
            viewer == "customer" and status == "awaiting_customer_confirmation"
        ),
        can_review=viewer == "customer" and status == "completed" and not has_review,
        has_review=has_review,
        review_id=review_id,
        review_aspect_count=aspect_count,
        can_retry_structuring=can_retry,
    )


@app.get("/providers/me/bookings", response_model=List[BookingResponse])
def list_provider_bookings(user=Depends(_require_bearer_user)):
    """Ongoing and recently completed bookings for the signed-in provider."""
    profile = _fetch_provider_profile(user.id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")

    try:
        result = (
            supabase.table("service_bookings")
            .select("*")
            .eq("provider_id", str(profile["id"]))
            .in_(
                "status",
                [
                    "confirmed",
                    "in_progress",
                    "awaiting_customer_confirmation",
                    "completed",
                ],
            )
            .order("created_at", desc=True)
            .execute()
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return [
        _booking_to_response(row, viewer="provider")
        for row in (result.data or [])
    ]


@app.post(
    "/providers/me/bookings/{booking_id}/complete",
    response_model=BookingResponse,
)
def provider_mark_booking_complete(
    booking_id: str,
    user=Depends(_require_bearer_user),
):
    """
    Provider marks the service complete first.

    Moves in_progress → awaiting_customer_confirmation (provider is no longer busy).
    """
    profile = _fetch_provider_profile(user.id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found")

    booking = _fetch_booking(booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    if str(booking["provider_id"]) != str(profile["id"]):
        raise HTTPException(status_code=403, detail="Not your booking")
    if booking.get("status") != "in_progress":
        raise HTTPException(
            status_code=400,
            detail="Only in-progress bookings can be marked complete by the provider",
        )

    try:
        result = (
            supabase.table("service_bookings")
            .update({"status": "awaiting_customer_confirmation"})
            .eq("id", booking_id)
            .execute()
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if not result.data:
        raise HTTPException(status_code=500, detail="Failed to update booking")
    return _booking_to_response(result.data[0], viewer="provider")


@app.get("/customers/me/bookings", response_model=List[BookingResponse])
def list_customer_bookings(user=Depends(_require_customer_user)):
    """Ongoing and completed bookings for the signed-in customer."""
    try:
        result = (
            supabase.table("service_bookings")
            .select("*")
            .eq("customer_id", user.id)
            .in_(
                "status",
                [
                    "confirmed",
                    "in_progress",
                    "awaiting_customer_confirmation",
                    "completed",
                ],
            )
            .order("created_at", desc=True)
            .execute()
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return [
        _booking_to_response(row, viewer="customer")
        for row in (result.data or [])
    ]


@app.post(
    "/customers/me/bookings/{booking_id}/complete",
    response_model=BookingResponse,
)
def customer_confirm_booking_complete(
    booking_id: str,
    user=Depends(_require_customer_user),
):
    """
    Customer confirms completion after the provider marked the service done.

    Moves awaiting_customer_confirmation → completed (review becomes available).
    """
    booking = _fetch_booking(booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    if str(booking["customer_id"]) != str(user.id):
        raise HTTPException(status_code=403, detail="Not your booking")
    if booking.get("status") != "awaiting_customer_confirmation":
        raise HTTPException(
            status_code=400,
            detail="Wait until the provider marks the service complete first",
        )

    try:
        result = (
            supabase.table("service_bookings")
            .update({"status": "completed"})
            .eq("id", booking_id)
            .execute()
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if not result.data:
        raise HTTPException(status_code=500, detail="Failed to update booking")

    # Keep the linked request in sync when possible.
    try:
        supabase.table("service_requests").update(
            {"status": "completed", "updated_at": datetime.now(timezone.utc).isoformat()}
        ).eq("id", str(booking["request_id"])).execute()
    except Exception:
        pass

    return _booking_to_response(result.data[0], viewer="customer")


@app.post(
    "/customers/me/bookings/{booking_id}/review",
    response_model=ProviderReviewResponse,
)
async def submit_provider_review(
    booking_id: str,
    body: ProviderReviewBody,
    user=Depends(_require_customer_user),
):
    """
    Submit a one-time provider review for a completed booking.

    Persists provider_reviews, then runs the review-structuring workflow into
    provider_review_aspects when review text is present.
    """
    booking = _fetch_booking(booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    if str(booking["customer_id"]) != str(user.id):
        raise HTTPException(status_code=403, detail="Not your booking")
    if booking.get("status") != "completed":
        raise HTTPException(
            status_code=400,
            detail="Reviews are only allowed after both parties mark the service done",
        )
    if _booking_has_review(booking_id):
        raise HTTPException(
            status_code=409,
            detail="A review was already submitted for this booking",
        )

    provider_profile_id = str(booking["provider_id"])
    payload = {
        "provider_id": provider_profile_id,
        "customer_user_id": user.id,
        "booking_id": booking_id,
        "rating": body.rating,
        "review_text": body.review_text,
    }

    try:
        insert_result = (
            supabase.table("provider_reviews").insert(payload).execute()
        )
    except Exception as exc:
        message = str(exc)
        if "uq_provider_reviews_booking" in message or "duplicate" in message.lower():
            raise HTTPException(
                status_code=409,
                detail=(
                    "A review was already submitted for this booking. "
                    "If structuring failed, use retry structuring instead."
                ),
            ) from exc
        raise HTTPException(status_code=500, detail=message) from exc

    if not insert_result.data:
        raise HTTPException(status_code=500, detail="Failed to save review")

    return await _structure_existing_review(
        review_row=insert_result.data[0],
        booking=booking,
    )


@app.post(
    "/customers/me/bookings/{booking_id}/review/structure",
    response_model=ProviderReviewResponse,
)
async def retry_provider_review_structuring(
    booking_id: str,
    user=Depends(_require_customer_user),
):
    """
    Retry review structuring for an already-submitted booking review.

    Use when provider_reviews was saved but provider_review_aspects was not
    (agent/approval/validation failure mid-flow). Safe to call repeatedly;
    store_review_aspects replaces previous aspect rows for that review.
    """
    booking = _fetch_booking(booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    if str(booking["customer_id"]) != str(user.id):
        raise HTTPException(status_code=403, detail="Not your booking")
    if booking.get("status") != "completed":
        raise HTTPException(
            status_code=400,
            detail="Reviews are only structured after the booking is completed",
        )

    review_row = _fetch_booking_review(booking_id)
    if review_row is None:
        raise HTTPException(
            status_code=404,
            detail="No review found for this booking. Submit a review first.",
        )

    return await _structure_existing_review(
        review_row=review_row,
        booking=booking,
    )

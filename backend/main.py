import pathlib
import sys

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from models import (
    CustomerRequestBody,
    ServiceRequestCreate,
    ServiceRequestRefinementResponse,
    ServiceRequestRefineSubmit,
    ClarificationQuestion,
)
from database import supabase
from uuid import uuid4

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

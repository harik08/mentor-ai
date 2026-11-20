from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
from app.memory.memory_manager import MemoryManager

router = APIRouter(prefix="/api/mentor", tags=["mentor"])
memory_manager = MemoryManager()

class DirectiveCreateRequest(BaseModel):
    user_id: int
    directive: str
    assigned_date: Optional[str] = None

class DirectiveVerifyRequest(BaseModel):
    status: str # "verified" or "failed"
    verification_notes: Optional[str] = ""

@router.get("/status")
async def get_mentor_status(user_id: int = Query(..., description="User ID")):
    """Returns autonomous protocol, compliance score, and today's assigned directives."""
    try:
        return memory_manager.get_mentor_status(user_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail="The action could not be completed. Please retry.")

@router.post("/directives")
async def create_directive(req: DirectiveCreateRequest):
    """Assigns a new directive to the user and tracks it as a commitment (P10)."""
    try:
        directive = memory_manager.create_mentor_directive(req.user_id, req.directive, req.assigned_date)
        if not directive:
            raise HTTPException(status_code=500, detail="Failed to create directive")
            
        # Also create a commitment record (P10)
        try:
            from app.accountability import store
            store.create_commitment(
                user_id=req.user_id,
                title=req.directive,
                kind="directive",
                source="mentor",
                schedule_json='{"freq":"once"}'
            )
        except Exception as c_err:
            pass
            
        return directive
    except Exception as e:
        raise HTTPException(status_code=500, detail="The action could not be completed. Please retry.")

@router.post("/directives/{directive_id}/verify")
async def verify_directive(directive_id: int, req: DirectiveVerifyRequest):
    """Updates directive status (verified or failed) and recalculates compliance."""
    try:
        if req.status not in ["verified", "failed", "assigned"]:
            raise HTTPException(status_code=400, detail="Invalid status")
        memory_manager.update_directive_status(directive_id, req.status, req.verification_notes or "")
        return {"status": "ok", "directive_id": directive_id, "updated_status": req.status}
    except Exception as e:
        raise HTTPException(status_code=500, detail="The action could not be completed. Please retry.")

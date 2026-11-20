from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional, List
from app.memory.memory_manager import MemoryManager

router = APIRouter(prefix="/api/audit", tags=["life_audit"])
memory_manager = MemoryManager()

class LifeAuditSubmitRequest(BaseModel):
    user_id: int
    sleep_bedtime: Optional[str] = "00:00"
    sleep_waketime: Optional[str] = "08:00"
    primary_distractions: Optional[List[str]] = []
    hours_lost_daily: Optional[float] = 0.0
    core_goals: Optional[List[str]] = []
    friction_pattern: Optional[str] = ""
    authority_accepted: Optional[bool] = True

class LifeAuditResetRequest(BaseModel):
    user_id: int

@router.get("/status")
async def get_audit_status(user_id: int = Query(..., description="User ID")):
    """Returns whether the user has completed their Life Audit baseline assessment."""
    try:
        audit = memory_manager.get_life_audit(user_id)
        # Check if user has previous messages (is existing user)
        history = memory_manager.get_user_profile(user_id)
        interaction_count = history.get("interaction_count", 0) if history else 0
        
        return {
            "user_id": user_id,
            "completed": audit is not None,
            "is_new_user": interaction_count == 0,
            "interaction_count": interaction_count,
            "audit": audit
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail="The action could not be completed. Please retry.")

@router.post("/submit")
async def submit_life_audit(req: LifeAuditSubmitRequest):
    """Processes the Life Audit assessment, seeds memories, cognitive profile, and initial directives."""
    try:
        audit_data = req.dict()
        result = memory_manager.save_life_audit(req.user_id, audit_data)
        return {"status": "ok", "audit": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail="The action could not be completed. Please retry.")

@router.post("/reset")
async def reset_life_audit(req: LifeAuditResetRequest):
    """Resets Life Audit baseline for user."""
    try:
        memory_manager.reset_life_audit(req.user_id)
        return {"status": "ok", "user_id": req.user_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail="The action could not be completed. Please retry.")

"""
app/routers/checkin_router.py — FastAPI Router for Daily Accountability & Life Ticker.
"""
from fastapi import APIRouter, HTTPException, Query, Body
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List, Literal
from app.services.checkin_service import checkin_service
from app.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/checkin", tags=["Daily Check-ins & Life Ticker"])


class SubmitCheckinRequest(BaseModel):
    user_id: int
    checkin_type: Literal['morning', 'midday', 'evening']
    target_date: Optional[str] = None
    day_score: int = Field(5, ge=1, le=10)
    primary_win: Optional[str] = ""
    primary_blocker: Optional[str] = ""
    tomorrow_top_priority: Optional[str] = ""
    hours_slept: Optional[float] = 0.0
    energy_level: Optional[int] = Field(3, ge=1, le=5)
    notes: Optional[str] = ""


class NudgeRespondRequest(BaseModel):
    nudge_id: int
    action: Literal['completed', 'dismissed'] = 'completed'


@router.get("/status")
def get_status(user_id: int = Query(...), date: Optional[str] = Query(None)):
    """Get the user's checkin completion status, pending nudges, and streaks."""
    try:
        return checkin_service.get_checkin_status(user_id=user_id, target_date=date)
    except Exception as e:
        logger.error(f"Error fetching checkin status: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="The action could not be completed. Please retry.")


@router.post("/submit")
def submit_checkin(req: SubmitCheckinRequest):
    """Submit a daily check-in (morning, midday, or evening)."""
    try:
        return checkin_service.save_daily_checkin(
            user_id=req.user_id,
            checkin_type=req.checkin_type,
            target_date=req.target_date,
            day_score=req.day_score,
            primary_win=req.primary_win or "",
            primary_blocker=req.primary_blocker or "",
            tomorrow_top_priority=req.tomorrow_top_priority or "",
            hours_slept=req.hours_slept or 0.0,
            energy_level=req.energy_level or 3,
            notes=req.notes or ""
        )
    except ValueError as e:
        raise HTTPException(422, str(e))
    except Exception as e:
        logger.error(f"Error submitting daily checkin: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="The action could not be completed. Please retry.")


@router.get("/ticker")
def get_ticker(user_id: int = Query(...)):
    """Get the live life ticker metrics (wake/bed boundaries, elapsed %, phase, time left)."""
    try:
        return checkin_service.get_life_ticker_data(user_id=user_id)
    except Exception as e:
        logger.error(f"Error getting life ticker data: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="The action could not be completed. Please retry.")


@router.get("/history")
def get_history(user_id: int = Query(...), days: int = Query(7, ge=1, le=90)):
    """Get recent check-in history."""
    try:
        return checkin_service.get_checkin_history(user_id=user_id, days=days)
    except Exception as e:
        logger.error(f"Error fetching checkin history: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="The action could not be completed. Please retry.")


@router.post("/nudge/respond")
def respond_nudge(req: NudgeRespondRequest):
    """Respond to or dismiss a check-in nudge."""
    try:
        success = checkin_service.respond_nudge(nudge_id=req.nudge_id, action=req.action)
        return {"status": "ok", "nudge_id": req.nudge_id, "action": req.action}
    except Exception as e:
        logger.error(f"Error responding to nudge: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="The action could not be completed. Please retry.")

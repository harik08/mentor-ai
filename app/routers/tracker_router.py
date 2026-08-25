"""
app/routers/tracker_router.py — FastAPI Router for Daily Accountability Tracker and Commitments.
Mounted at /api/tracker.
"""
from fastapi import APIRouter, HTTPException, status, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime, date, timedelta

from app.accountability import tracker, store
from app.accountability.models import InstanceStatus, CommitmentKind
from app.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/tracker", tags=["tracker"])


# ─────────────────────────────────────────────────────────────
# Request / Response Schemas
# ─────────────────────────────────────────────────────────────

class StatusUpdateRequest(BaseModel):
    status: str
    note: Optional[str] = ""
    skip_reason: Optional[str] = ""
    confirmed: Optional[bool] = False


class CommitmentCreateRequest(BaseModel):
    user_id: int
    title: str
    description: Optional[str] = ""
    kind: Optional[str] = "habit"
    schedule_json: Optional[str] = '{"freq":"daily"}'
    time_of_day: Optional[str] = ""
    grace_minutes: Optional[int] = 0
    start_date: Optional[str] = ""
    end_date: Optional[str] = ""
    deadline_date: Optional[str] = ""
    priority: Optional[int] = 2
    goal_id: Optional[int] = None


class CommitmentUpdateRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    kind: Optional[str] = None
    schedule_json: Optional[str] = None
    time_of_day: Optional[str] = None
    grace_minutes: Optional[int] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    deadline_date: Optional[str] = None
    priority: Optional[int] = None
    is_active: Optional[int] = None
    goal_id: Optional[int] = None


# ─────────────────────────────────────────────────────────────
# Endpoints
# ─────────────────────────────────────────────────────────────

@router.get("/day")
async def get_day(user_id: int, date: Optional[str] = None):
    """Retrieves the full day view and materializes instances if needed."""
    try:
        view = tracker.get_day_view(user_id=user_id, day=date)
        return view
    except Exception as e:
        logger.error(f"Error fetching day view for user {user_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/week")
async def get_week(user_id: int, start: Optional[str] = None):
    """
    Retrieves 7 days of tracker summary counts for a heatmap/weekly review.
    Defaults to the 7-day window ending on the current accountability day.
    """
    try:
        end_day_str = tracker.accountability_day()
        if start:
            start_date = date.fromisoformat(start)
        else:
            end_date = date.fromisoformat(end_day_str)
            start_date = end_date - timedelta(days=6)
            
        days = []
        for i in range(7):
            curr_d = (start_date + timedelta(days=i)).isoformat()
            view = tracker.get_day_view(user_id=user_id, day=curr_d)
            days.append({
                "date": curr_d,
                "counts": view["counts"],
                "completion_rate": view["completion_rate"]
            })
            
        return {"user_id": user_id, "week": days}
    except Exception as e:
        logger.error(f"Error fetching weekly tracker for user {user_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/instances/{instance_id}/skip-intent")
async def skip_intent(instance_id: int):
    """Returns friction payload before allowing a skip. Writes nothing."""
    try:
        payload = tracker.get_skip_intent(instance_id=instance_id)
        return payload
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(ve))
    except Exception as e:
        logger.error(f"Error getting skip intent for instance {instance_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/instances/{instance_id}/status")
async def update_instance_status(instance_id: int, req: StatusUpdateRequest):
    """
    Updates the status of an instance. Forces recorded_by='user'.
    If status='skipped' and confirmation or reason is missing, returns HTTP 409
    with the skip-intent friction payload in the response body.
    """
    valid_statuses = {"done", "skipped", "missed", "pending"}
    if req.status not in valid_statuses:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid status '{req.status}'. Must be one of {valid_statuses}"
        )
        
    if req.status == "skipped":
        if not req.confirmed or not req.skip_reason or not req.skip_reason.strip():
            try:
                friction_payload = tracker.get_skip_intent(instance_id=instance_id)
            except Exception:
                friction_payload = {"error": "Skipping requires confirmed=true and a valid skip_reason."}
            return JSONResponse(status_code=status.HTTP_409_CONFLICT, content=friction_payload)
            
    try:
        updated = tracker.record_status(
            instance_id=instance_id,
            status=req.status,
            note=req.note or "",
            recorded_by="user",
            skip_confirmed=bool(req.confirmed),
            skip_reason=req.skip_reason or ""
        )
        return updated
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))
    except PermissionError as pe:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(pe))
    except Exception as e:
        logger.error(f"Error recording status for instance {instance_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/commitments")
async def list_commitments(user_id: int, include_inactive: bool = False):
    """Lists commitments for a user."""
    try:
        commitments = store.list_all_commitments(user_id=user_id, include_inactive=include_inactive)
        return {"commitments": commitments}
    except Exception as e:
        logger.error(f"Error listing commitments for user {user_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/commitments")
async def create_commitment(req: CommitmentCreateRequest):
    """Creates a new commitment and optionally materializes it for today."""
    try:
        new_id = store.create_commitment(
            user_id=req.user_id,
            title=req.title,
            description=req.description or "",
            kind=req.kind or "habit",
            source="user",
            schedule_json=req.schedule_json or '{"freq":"daily"}',
            time_of_day=req.time_of_day or "",
            grace_minutes=req.grace_minutes or 0,
            start_date=req.start_date or "",
            end_date=req.end_date or "",
            deadline_date=req.deadline_date or "",
            priority=req.priority or 2,
            goal_id=req.goal_id
        )
        if new_id < 0:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to create commitment")
            
        # Materialize for today
        tracker.materialize_day(req.user_id)
        
        return {"status": "ok", "id": new_id}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating commitment: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.put("/commitments/{commitment_id}")
async def update_commitment_endpoint(commitment_id: int, req: CommitmentUpdateRequest):
    """Updates fields on an existing commitment."""
    fields = req.model_dump(exclude_unset=True)
    if not fields:
        return {"status": "ok"}
    try:
        success = store.update_commitment(commitment_id=commitment_id, **fields)
        if not success:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commitment not found or update failed")
        return {"status": "ok"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating commitment {commitment_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.delete("/commitments/{commitment_id}")
async def delete_commitment(commitment_id: int):
    """Soft deactivates a commitment (never hard deletes)."""
    try:
        success = store.deactivate_commitment(commitment_id=commitment_id)
        if not success:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commitment not found")
        return {"status": "ok", "deactivated_id": commitment_id}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deactivating commitment {commitment_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/state")
async def get_state(user_id: int):
    """Returns the full accountability state (connected to engine in P5)."""
    try:
        try:
            from app.accountability.engine import compute_state
            state = compute_state(user_id)
            from dataclasses import asdict
            return asdict(state)
        except ImportError:
            # P4 stub before P5 engine is created
            today_str = tracker.accountability_day()
            day_view = tracker.get_day_view(user_id, today_str)
            return {
                "date": today_str,
                "due_today": [it for it in day_view["items"] if it["status"] == "pending"],
                "completed_today": [it for it in day_view["items"] if it["status"] == "done"],
                "missed_yesterday": [],
                "overdue": [],
                "repeated_failures": [],
                "streaks": [],
                "upcoming_deadlines": [],
                "stalled_goals": [],
                "completed_goals_recent": [],
                "last_checkin_hours": None,
                "compliance_7d": day_view["completion_rate"],
                "unresolved": [it for it in day_view["items"] if it["status"] == "unknown"]
            }
    except Exception as e:
        logger.error(f"Error fetching state for user {user_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

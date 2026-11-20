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


from app.utils.tz import now_ist, today_ist


@router.get("/today")
async def get_today():
    """Single source of truth for 'what day is it' — IST with 02:00 rollover applied."""
    now = now_ist()
    return {
        "accountability_day": tracker.accountability_day(),
        "calendar_date": today_ist().isoformat(),
        "server_time": now.strftime("%H:%M"),
        "timezone": "Asia/Kolkata",
        "rollover_hour": tracker.ACC_DAY_ROLLOVER_HOUR,
    }


# ─────────────────────────────────────────────────────────────
# Request / Response Schemas
# ─────────────────────────────────────────────────────────────

class StatusUpdateRequest(BaseModel):
    status: str
    note: Optional[str] = ""
    skip_reason: Optional[str] = ""
    confirmed: Optional[bool] = False


class MarkAllDoneRequest(BaseModel):
    user_id: int = 12345
    date: Optional[str] = None


class CommitmentCreateRequest(BaseModel):
    user_id: int
    title: str
    description: Optional[str] = ""
    kind: Optional[str] = "habit"
    schedule_json: Optional[Any] = '{"freq":"daily"}'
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
    schedule_json: Optional[Any] = None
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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")


@router.get("/week")
async def get_week(user_id: int, start: Optional[str] = None):
    """
    Retrieves 7 days of tracker summary counts for a heatmap/weekly review.
    Defaults to the 7-day window ending on the current accountability day.
    """
    try:
        end_day_str = tracker.accountability_day()
        if start:
            start_date_val = date.fromisoformat(start)
        else:
            end_date_val = date.fromisoformat(end_day_str)
            start_date_val = end_date_val - timedelta(days=6)
            
        days = []
        for i in range(7):
            curr_d = (start_date_val + timedelta(days=i)).isoformat()
            view = tracker.get_day_view(user_id=user_id, day=curr_d)
            days.append({
                "date": curr_d,
                "counts": view["counts"],
                "completion_rate": view["completion_rate"]
            })
            
        return {"user_id": user_id, "week": days}
    except Exception as e:
        logger.error(f"Error fetching weekly tracker for user {user_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")


@router.get("/month")
async def get_month(user_id: int = 12345, year: Optional[int] = None, month: Optional[int] = None):
    """
    Retrieves month grid summary for a user with status dot indicators for each day.
    """
    import json
    try:
        now = datetime.now()
        y = year or now.year
        m = month or now.month
        
        first_day = date(y, m, 1)
        if m == 12:
            last_day = date(y + 1, 1, 1) - timedelta(days=1)
        else:
            last_day = date(y, m + 1, 1) - timedelta(days=1)
            
        start_str = first_day.isoformat()
        end_str = last_day.isoformat()
        
        today_str = tracker.accountability_day()
        if start_str <= today_str <= end_str:
            tracker.materialize_day(user_id, today_str)
            
        instances = store.list_instances(user_id, start_date=start_str, end_date=end_str)
        
        days_map: Dict[str, Dict[str, Any]] = {}
        for inst in instances:
            d_str = inst["due_date"]
            if d_str not in days_map:
                days_map[d_str] = {
                    "total": 0,
                    "done": 0,
                    "pending": 0,
                    "skipped": 0,
                    "missed": 0,
                }
            st = inst["status"]
            if st in days_map[d_str]:
                days_map[d_str][st] += 1
            days_map[d_str]["total"] += 1
            
        day_summaries = {}
        for d_str, counts in days_map.items():
            if counts["done"] == counts["total"] and counts["total"] > 0:
                day_status = "completed"
            elif counts["missed"] > 0:
                day_status = "missed"
            elif counts["done"] > 0:
                day_status = "partial"
            else:
                day_status = "pending"
            day_summaries[d_str] = {
                "counts": counts,
                "status": day_status,
                "completion_rate": round(counts["done"] / counts["total"], 2) if counts["total"] > 0 else 0.0
            }
            
        return {
            "user_id": user_id,
            "year": y,
            "month": m,
            "days": day_summaries
        }
    except Exception as e:
        logger.error(f"Error fetching month view for user {user_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")


@router.post("/mark-all-done")
async def mark_all_done(req: MarkAllDoneRequest):
    """Marks all pending commitment instances for a date as done."""
    try:
        target_date = req.date or tracker.accountability_day()
        tracker.materialize_day(req.user_id, target_date)
        instances = store.list_instances(req.user_id, start_date=target_date, end_date=target_date, statuses=["pending", "unknown"])
        
        updated_count = 0
        for inst in instances:
            success = tracker.record_status(
                instance_id=inst["id"],
                status="done",
                note="Marked all done",
                recorded_by="user"
            )
            if success:
                updated_count += 1
                
        return {"status": "ok", "date": target_date, "updated_count": updated_count}
    except Exception as e:
        logger.error(f"Error marking all done for user {req.user_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")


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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")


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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")


@router.get("/commitments")
async def list_commitments(user_id: int, include_inactive: bool = False):
    """Lists commitments for a user."""
    try:
        commitments = store.list_all_commitments(user_id=user_id, include_inactive=include_inactive)
        return {"commitments": commitments}
    except Exception as e:
        logger.error(f"Error listing commitments for user {user_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")


@router.post("/commitments")
async def create_commitment(req: CommitmentCreateRequest):
    """Creates a new commitment and optionally materializes it for today."""
    import json
    try:
        schedule_val = req.schedule_json
        if isinstance(schedule_val, dict):
            schedule_str = json.dumps(schedule_val)
        elif isinstance(schedule_val, str) and schedule_val.strip():
            try:
                json.loads(schedule_val)
                schedule_str = schedule_val.strip()
            except Exception:
                schedule_str = '{"freq":"daily"}'
        else:
            schedule_str = '{"freq":"daily"}'

        new_id = store.create_commitment(
            user_id=req.user_id,
            title=req.title,
            description=req.description or "",
            kind=req.kind or "habit",
            source="user",
            schedule_json=schedule_str,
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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")


@router.put("/commitments/{commitment_id}")
async def update_commitment_endpoint(commitment_id: int, req: CommitmentUpdateRequest):
    """Updates fields on an existing commitment."""
    import json
    fields = req.model_dump(exclude_unset=True)
    if not fields:
        return {"status": "ok"}
        
    if "schedule_json" in fields and fields["schedule_json"] is not None:
        val = fields["schedule_json"]
        if isinstance(val, dict):
            fields["schedule_json"] = json.dumps(val)
        elif isinstance(val, str) and val.strip():
            try:
                json.loads(val)
                fields["schedule_json"] = val.strip()
            except Exception:
                fields["schedule_json"] = '{"freq":"daily"}'

    try:
        success = store.update_commitment(commitment_id=commitment_id, **fields)
        if not success:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commitment not found or update failed")
        return {"status": "ok"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating commitment {commitment_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")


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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")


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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="The action could not be completed. Please retry.")

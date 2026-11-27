"""
app/routers/game_router.py — Leveling system API, mounted at /api/game (owner-only: the app-wide
require_owner dependency applies, like every other router). Spec: docs/GAME_DESIGN.md.
"""
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.game import service
from app.services.auth_service import OWNER_ID
from app.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/game", tags=["game"])

_FAIL = "The action could not be completed. Please retry."


class BreakdownRequest(BaseModel):
    note: Optional[str] = ""
    intensity: int = Field(2, ge=1, le=3)


class AckRequest(BaseModel):
    level: Optional[int] = None
    titles: List[str] = []


class PreferencesRequest(BaseModel):
    mentor_game_voice: Optional[bool] = None


class SideQuestRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    stat: Optional[str] = None


def _fail(e: Exception):
    if isinstance(e, service.GameError):
        raise HTTPException(status_code=e.code, detail=str(e))
    logger.error(f"game router error: {e}")
    raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=_FAIL)


@router.get("/status")
async def get_status():
    try:
        return service.get_status(OWNER_ID)
    except Exception as e:
        _fail(e)


@router.get("/quests")
async def get_quests():
    try:
        return service.get_quests(OWNER_ID)
    except Exception as e:
        _fail(e)


@router.get("/log")
async def get_log(limit: int = Query(50, ge=1, le=500)):
    try:
        return service.get_log(OWNER_ID, limit=limit)
    except Exception as e:
        _fail(e)


@router.post("/breakdowns")
async def post_breakdown(req: BreakdownRequest):
    try:
        b = service.log_breakdown(OWNER_ID, "user", req.intensity, req.note or "")
        return {"breakdown": b, "status": service.get_status(OWNER_ID)}
    except Exception as e:
        _fail(e)


@router.get("/breakdowns")
async def list_breakdowns(days: int = Query(30, ge=0, le=3650)):
    try:
        return service.list_breakdowns(OWNER_ID, days=days)
    except Exception as e:
        _fail(e)


@router.delete("/breakdowns/{breakdown_id}")
async def dismiss_breakdown(breakdown_id: int):
    try:
        b = service.dismiss_breakdown(OWNER_ID, breakdown_id)
        if b is None:
            raise HTTPException(status_code=404, detail="Breakdown not found.")
        return {"breakdown": b, "status": service.get_status(OWNER_ID)}
    except HTTPException:
        raise
    except Exception as e:
        _fail(e)


@router.post("/ack")
async def ack(req: AckRequest):
    try:
        return service.ack(OWNER_ID, level=req.level, titles=req.titles)
    except Exception as e:
        _fail(e)


@router.post("/preferences")
async def preferences(req: PreferencesRequest):
    try:
        return service.set_preferences(OWNER_ID, mentor_game_voice=req.mentor_game_voice)
    except Exception as e:
        _fail(e)


@router.get("/side-quests")
async def list_side_quests(status_filter: Optional[str] = Query("pending", alias="status")):
    try:
        return service.list_side_quests(OWNER_ID, status_filter or None)
    except Exception as e:
        _fail(e)


@router.post("/side-quests")
async def propose_side_quest(req: SideQuestRequest):
    try:
        return service.create_side_quest(OWNER_ID, req.title, req.stat)
    except Exception as e:
        _fail(e)


@router.post("/side-quests/{quest_id}/confirm")
async def confirm_side_quest(quest_id: int):
    try:
        quest = service.confirm_side_quest(OWNER_ID, quest_id)
        return {"side_quest": quest, "status": service.get_status(OWNER_ID)}
    except Exception as e:
        _fail(e)


@router.delete("/side-quests/{quest_id}")
async def reject_side_quest(quest_id: int):
    try:
        if not service.reject_side_quest(OWNER_ID, quest_id):
            raise HTTPException(status_code=404, detail="Side quest not found.")
        return {"status": "rejected", "id": quest_id}
    except HTTPException:
        raise
    except Exception as e:
        _fail(e)

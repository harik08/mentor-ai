"""
app/routers/suggestion_router.py — mentor-proposed goals, habits and tasks, mounted at /api/suggestions
(owner-only via the app-wide require_owner dependency).
"""
import asyncio
from typing import Optional

from fastapi import APIRouter, HTTPException, status as http_status
from pydantic import BaseModel, Field

from app.memory import suggestions
from app.services.auth_service import OWNER_ID
from app.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/suggestions", tags=["suggestions"])

_FAIL = "The action could not be completed. Please retry."


class AcceptRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    kind: Optional[str] = None
    category: Optional[str] = Field(default=None, max_length=80)
    due_date: Optional[str] = Field(default=None, max_length=10)
    time_of_day: Optional[str] = Field(default=None, max_length=5)
    goal_id: Optional[int] = None
    why: Optional[str] = Field(default=None, max_length=500)


class DismissRequest(BaseModel):
    forever: bool = False


def _manager():
    from app.main import memory_manager
    return memory_manager


def _fail(error: Exception):
    if isinstance(error, suggestions.SuggestionError):
        raise HTTPException(status_code=error.code, detail=str(error))
    logger.error("suggestion router error: %s", error)
    raise HTTPException(status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR, detail=_FAIL)


@router.get("")
async def list_suggestions(status: Optional[str] = None):
    try:
        return await asyncio.to_thread(suggestions.list_suggestions, _manager().db_path, OWNER_ID, status)
    except Exception as error:
        _fail(error)


@router.post("/{suggestion_id}/accept")
async def accept_suggestion(suggestion_id: int, req: Optional[AcceptRequest] = None):
    try:
        edits = req.model_dump(exclude_none=True) if req else {}
        return await asyncio.to_thread(suggestions.accept, _manager(), OWNER_ID, suggestion_id, edits)
    except Exception as error:
        _fail(error)


@router.post("/{suggestion_id}/dismiss")
async def dismiss_suggestion(suggestion_id: int, req: Optional[DismissRequest] = None):
    try:
        return await asyncio.to_thread(suggestions.dismiss, _manager().db_path, OWNER_ID, suggestion_id,
                                       bool(req and req.forever))
    except Exception as error:
        _fail(error)


@router.post("/{suggestion_id}/snooze")
async def snooze_suggestion(suggestion_id: int):
    try:
        return await asyncio.to_thread(suggestions.snooze, _manager().db_path, OWNER_ID, suggestion_id)
    except Exception as error:
        _fail(error)

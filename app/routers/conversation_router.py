"""
app/routers/conversation_router.py — GET /api/conversation/opener (owner-only via the app-wide dependency).
"""
from fastapi import APIRouter

from app.accountability import tracker
from app.memory import day_opener
from app.services.auth_service import OWNER_ID
from app.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/conversation", tags=["conversation"])


@router.get("/opener")
async def get_opener():
    """A short question about the owner's day. Never fails: falls back to a fixed line."""
    try:
        from app.main import memory_manager
        return await day_opener.get_opener(memory_manager.db_path, OWNER_ID)
    except Exception as error:
        logger.warning("opener failed: %s", type(error).__name__)
        part = day_opener.part_of_day()
        return {"text": day_opener.FALLBACKS[part], "day": tracker.accountability_day(), "part": part}

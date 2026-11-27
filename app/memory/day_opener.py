"""The day opener: one short, specific question about the owner's day, shown when they open a new chat.

Cached per (accountability day, part of day). The model call has a short timeout and a deterministic
fallback, so asking for an opener never fails.
"""
import asyncio
import sqlite3
from contextlib import closing
from typing import Any, Dict, Optional

from app.accountability import store, tracker
from app.config.settings import settings
from app.services.router import llm_router
from app.utils.logger import get_logger
from app.utils.tz import now_ist

logger = get_logger(__name__)

OPENER_TIMEOUT_SECONDS = 6.0
MAX_OPENER_CHARS = 400

FALLBACKS = {
    "morning": "Morning. What's the day looking like for you?",
    "afternoon": "Hey. How's your day going so far?",
    "evening": "Hey, how did today go? Tell me about it.",
    "night": "Still up? How was your day, really?",
}

OPENER_PROMPT = """You write the first line a personal mentor says when its owner opens a new conversation. It is {part} for them (local time).

Write ONE or TWO short sentences, warm and natural, asking about their day. Be specific: pick one concrete thing from the context below (something going on in their life, a person, today's plans) and ask about it, like a friend who remembers. Never sound like a form or a therapist, never say "How can I help", never mention trackers, streaks, XP, levels, games, or that you are an AI. Do not claim anything happened that the context does not say. Output only the text, no quotes.

WHAT IS GOING ON IN THEIR LIFE:
{going_on}

IMPORTANT PEOPLE:
{people}

TODAY'S PLANS:
{plans}

LAST CONVERSATION (summary):
{last}"""


def part_of_day(moment=None) -> str:
    hour = (moment or now_ist()).hour
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 17:
        return "afternoon"
    if 17 <= hour < 22:
        return "evening"
    return "night"


def _connect(db_path: Optional[str]) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or store.DB_PATH, timeout=15)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS day_openers (user_id INTEGER NOT NULL, day TEXT NOT NULL, part TEXT NOT NULL, "
        "text TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (user_id, day, part))")
    return conn


def _cached(db_path, user_id, day, part) -> Optional[str]:
    with closing(_connect(db_path)) as conn:
        row = conn.execute("SELECT text FROM day_openers WHERE user_id=? AND day=? AND part=?",
                           (user_id, day, part)).fetchone()
    return row[0] if row else None


def _save(db_path, user_id, day, part, text) -> None:
    with closing(_connect(db_path)) as conn, conn:
        conn.execute("INSERT OR REPLACE INTO day_openers (user_id, day, part, text) VALUES (?,?,?,?)",
                     (user_id, day, part, text))


def _context(db_path, user_id) -> Dict[str, str]:
    from app.memory import portrait
    data = portrait.get_portrait(db_path or store.DB_PATH, user_id)["portrait"]
    try:
        items = tracker.get_day_view(user_id, db_path=db_path)["items"]
        plans = "; ".join(i["title"] for i in items[:8])
    except Exception:
        plans = ""
    last = ""
    try:
        with closing(sqlite3.connect(db_path or store.DB_PATH, timeout=15)) as conn:
            row = conn.execute(
                "SELECT c.summary FROM conversation_summaries c JOIN chat_sessions s ON s.session_hash=c.session_hash "
                "WHERE s.user_id=? ORDER BY c.created_at DESC LIMIT 1", (user_id,)).fetchone()
            last = (row[0] if row else "")[:600]
    except sqlite3.Error:
        pass
    return {"going_on": "\n".join(f"- {i}" for i in data.get("whats_going_on", [])[:6]) or "(unknown)",
            "people": "\n".join(f"- {i}" for i in data.get("important_people", [])[:6]) or "(unknown)",
            "plans": plans or "(nothing planned)", "last": last or "(none)"}


async def _generate(db_path, user_id, part) -> Optional[str]:
    ctx = await asyncio.to_thread(_context, db_path, user_id)
    models = [m.strip() for m in settings.REASONING_FALLBACK_MODELS.split(",") if m.strip()]
    raw = await asyncio.wait_for(
        llm_router.get_response(
            user_message="Write the opening line.", system_prompt=OPENER_PROMPT.format(part=part, **ctx),
            chat_history=[], override_models=models, temperature=0.7, max_tokens=120),
        timeout=OPENER_TIMEOUT_SECONDS)
    text = " ".join(str(raw or "").split()).strip("\"“” ")
    return text[:MAX_OPENER_CHARS] if text else None


async def get_opener(db_path: Optional[str], user_id: int) -> Dict[str, Any]:
    """{"text", "day", "part"}; cached per day and part, deterministic fallback on any failure."""
    day, part = tracker.accountability_day(), part_of_day()
    try:
        text = await asyncio.to_thread(_cached, db_path, user_id, day, part)
        if text:
            return {"text": text, "day": day, "part": part}
    except Exception as error:
        logger.warning("opener cache unavailable: %s", type(error).__name__)
    try:
        text = await _generate(db_path, user_id, part)
    except Exception as error:
        logger.info("opener generation failed, using fallback: %s", type(error).__name__)
        text = None
    if not text:
        return {"text": FALLBACKS[part], "day": day, "part": part}   # not cached: try the model next time
    try:
        await asyncio.to_thread(_save, db_path, user_id, day, part, text)
    except Exception as error:
        logger.warning("opener not cached: %s", type(error).__name__)
    return {"text": text, "day": day, "part": part}

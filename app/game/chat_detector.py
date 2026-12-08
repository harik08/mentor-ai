"""
app/game/chat_detector.py — detects breakdowns and side quests in a chat message.

A cheap regex prefilter decides whether a message could contain either; only then is one small
LLM classification call made. Results go through the game service (which owns all scoring).
Everything here is best effort: failures are logged and swallowed, never raised to the chat turn.
"""
import asyncio
import difflib
import json
import re
from typing import Any, Dict, List, Optional

from app.config.settings import settings
from app.game import config as C
from app.game import service
from app.services.router import llm_router
from app.utils.logger import get_logger

logger = get_logger(__name__)

CLASSIFIER_TIMEOUT_SECONDS = 6.0
MAX_MESSAGE_CHARS = 5000

_BREAKDOWN_CUES = re.compile(
    r"\b(?:broke\s*down|breakdown|break\s*down|panic\s+attack|relaps(?:e|ed|ing)|falling\s+apart|"
    r"fell\s+apart|can'?t\s+(?:do\s+this|take\s+(?:it|this))\s+any\s*more|can'?t\s+go\s+on|overwhelmed|"
    r"spiral(?:l)?ing|spiral(?:l)?ed|crying\s+all\s+(?:day|night)|cried\s+all\s+(?:day|night)|"
    r"gave\s+up\s+on\s+everything|giving\s+up\s+on\s+everything|melt(?:ed|ing)\s*down|meltdown|"
    r"lost\s+it\s+today|hit\s+rock\s+bottom|couldn'?t\s+get\s+out\s+of\s+bed)\b", re.IGNORECASE)

_ACCOMPLISHMENT_CUES = re.compile(
    r"\b(?:i|i've|ive|i\s+just|i\s+also|i\s+finally)\s+(?:did|finished|completed|went|read|cooked|called|cleaned|"
    r"meditated|worked\s+out|exercised|ran|walked|studied|wrote|fixed|built|finally|started|organi[sz]ed|"
    r"cycled|swam|practi[sc]ed|learned|learnt|helped|visited|baked|submitted|applied|paid|booked|"
    r"made|did)\b|\bjust\s+(?:got\s+back|came\s+back|finished|completed)\b|\bgot\s+back\s+from\b|"
    r"\bi\s+(?:managed|was\s+able)\s+to\b", re.IGNORECASE)

_STAT_KEYS = set(C.STAT_ORDER)


def prefilter(text: str) -> Dict[str, bool]:
    """Deterministic cue check; no LLM involved. {'breakdown': bool, 'accomplishment': bool}."""
    text = text or ""
    return {"breakdown": bool(_BREAKDOWN_CUES.search(text)),
            "accomplishment": bool(_ACCOMPLISHMENT_CUES.search(text))}


def _clean_json(raw: Any) -> Optional[dict]:
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.IGNORECASE).strip()
    for candidate in (text, text[text.find("{"):text.rfind("}") + 1]):
        try:
            data = json.loads(candidate)
        except Exception:
            continue
        if isinstance(data, dict):
            return data
    return None


def parse_classification(raw: Any) -> Dict[str, Any]:
    """Defensive parse of the classifier output into a normalised, safe structure."""
    out: Dict[str, Any] = {"breakdown": None, "side_quest": None}
    data = _clean_json(raw)
    if not data:
        return out
    b = data.get("breakdown")
    if isinstance(b, dict) and b.get("is_breakdown") is True:
        try:
            intensity = max(1, min(3, int(b.get("intensity") or 2)))
        except (TypeError, ValueError):
            intensity = 2
        summary = b.get("summary")
        out["breakdown"] = {"intensity": intensity,
                            "summary": (summary.strip() if isinstance(summary, str) else "")[:300]}
    s = data.get("side_quest")
    if isinstance(s, dict) and s.get("is_accomplishment") is True:
        title = s.get("title")
        title = title.strip() if isinstance(title, str) else ""
        if title:
            stat = s.get("stat")
            out["side_quest"] = {"title": title[:200], "stat": stat if stat in _STAT_KEYS else None}
    return out


def _norm(title: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", (title or "").lower()).split())


def matches_tracked(title: str, tracked: List[str]) -> bool:
    """Fuzzy check: is this side-quest title already one of today's tracked commitments?"""
    t = _norm(title)
    if not t:
        return False
    t_words = set(t.split())
    for other in tracked:
        o = _norm(other)
        if not o:
            continue
        if t == o or t in o or o in t:
            return True
        if difflib.SequenceMatcher(None, t, o).ratio() >= 0.75:
            return True
        o_words = set(o.split())
        if o_words and len(t_words & o_words) / min(len(t_words), len(o_words)) >= 0.8:
            return True
    return False


CLASSIFIER_PROMPT = """You classify ONE message from a user to their personal mentor. Output only JSON:
{"breakdown": {"is_breakdown": bool, "intensity": 1-3, "summary": "short"},
 "side_quest": {"is_accomplishment": bool, "title": "short past-tense-free title, max 8 words", "stat": "str|vit|int|wil|wlt|cha"|null}}
breakdown.is_breakdown is true ONLY if the user describes a real breakdown, relapse, panic attack or collapse that happened to THEM now or today. False for mild stress, tiredness, hypotheticals, past events from long ago, jokes, or other people. Intensity 1 mild, 2 serious, 3 severe.
side_quest.is_accomplishment is true ONLY for a concrete good thing the user did themselves (exercise, study, chore, social, health, work step). False for plans, wishes, other people, and anything matching today's tracked commitments listed below. stat: str=strength/exercise, vit=health/sleep/food, int=learning/skills, wil=discipline/mindset, wlt=money/career, cha=social/communication; null if unsure."""


async def classify(text: str, tracked: List[str], hints: Dict[str, bool]) -> Dict[str, Any]:
    models = [m.strip() for m in settings.REASONING_FALLBACK_MODELS.split(",") if m.strip()]
    tracked_text = "; ".join(tracked[:15]) or "none"
    message = (f"Today's tracked commitments: {tracked_text}\n"
               f"Cues seen: breakdown={hints['breakdown']}, accomplishment={hints['accomplishment']}\n"
               f"User message: {text[:MAX_MESSAGE_CHARS]}")
    raw = await asyncio.wait_for(
        llm_router.get_response(
            user_message=message, system_prompt=CLASSIFIER_PROMPT, chat_history=[],
            override_models=models, response_format={"type": "json_object"},
            temperature=0.0, max_tokens=250),
        timeout=CLASSIFIER_TIMEOUT_SECONDS)
    return parse_classification(raw)


def _tracked_titles(user_id: int, db_path: Optional[str]) -> List[str]:
    from app.accountability import tracker
    view = tracker.get_day_view(user_id, db_path=db_path)
    return [i["title"] for i in view.get("items", []) if i.get("title")]


async def detect_and_record(user_id: int, text: str, db_path: Optional[str] = None,
                            is_cancelled=None) -> Dict[str, Any]:
    """
    Runs prefilter -> classifier -> game service. Returns {'breakdown_id', 'side_quest_id',
    'side_quest_title'} (ids None when nothing was recorded). Never raises.
    """
    result: Dict[str, Any] = {"breakdown_id": None, "side_quest_id": None, "side_quest_title": None}
    try:
        hints = prefilter(text)
        if not (hints["breakdown"] or hints["accomplishment"]):
            return result
        if not service.prompt_summary(user_id, db_path=db_path, force=True):
            return result  # game unavailable
        try:
            tracked = await asyncio.to_thread(_tracked_titles, user_id, db_path)
        except Exception as e:
            logger.warning("game detector: tracked titles unavailable: %s", type(e).__name__)
            tracked = []
        verdict = await classify(text, tracked, hints)
        if is_cancelled and is_cancelled():
            return result
        b, s = verdict["breakdown"], verdict["side_quest"]
        if b:
            try:
                row = await asyncio.to_thread(service.log_breakdown, user_id, "mentor", b["intensity"],
                                              b["summary"], db_path)
                if row:
                    result["breakdown_id"] = row["id"]
            except Exception as e:
                logger.warning("game detector: breakdown not logged: %s", type(e).__name__)
        # A breakdown message is not also a quest; and tracked commitments never become side quests.
        if s and not b and not matches_tracked(s["title"], tracked):
            try:
                pending = [q["title"] for q in service.list_side_quests(user_id, "pending", db_path)]
                if not matches_tracked(s["title"], pending):
                    quest = await asyncio.to_thread(service.create_side_quest, user_id, s["title"], s["stat"], db_path)
                    result["side_quest_id"] = quest["id"]
                    result["side_quest_title"] = quest["title"]
            except Exception as e:
                logger.warning("game detector: side quest not created: %s", type(e).__name__)
    except Exception as e:
        logger.warning("game detector failed: %s", type(e).__name__)
    return result


# ── turn bookkeeping (so Undo/Stop can take back what a turn created) ───────────
_turn_effects: Dict[str, Dict[str, Any]] = {}
_undone: set = set()
_MAX_TRACKED = 200


def _remember(turn_id: str, user_id: int, result: Dict[str, Any]) -> None:
    if len(_turn_effects) >= _MAX_TRACKED:
        _turn_effects.pop(next(iter(_turn_effects)), None)
    _turn_effects[turn_id] = {"user_id": user_id, **result}


def start_for_turn(user_id: int, turn_id: str, text: str, db_path: Optional[str] = None) -> Optional["asyncio.Task"]:
    """Starts detection concurrently with reply generation. Returns the task, or None if skipped."""
    if not any(prefilter(text).values()):
        return None

    async def run():
        res = await detect_and_record(user_id, text, db_path, is_cancelled=lambda: turn_id in _undone)
        if res["breakdown_id"] or res["side_quest_id"]:
            _remember(turn_id, user_id, res)
            if turn_id in _undone:               # undone while the write was in flight
                undo_turn(turn_id, db_path)
        return res

    return asyncio.create_task(run())


async def collect(task: Optional["asyncio.Task"], timeout: float = 4.0) -> Optional[Dict[str, Any]]:
    """Waits briefly for the detection task; never raises, never cancels it on timeout."""
    if task is None:
        return None
    try:
        return await asyncio.wait_for(asyncio.shield(task), timeout=timeout)
    except Exception as e:
        logger.info("game detector not ready in time: %s", type(e).__name__)
        return None


def undo_turn(turn_id: str, db_path: Optional[str] = None) -> None:
    """Takes back what this turn's detection created (dismiss breakdown, reject pending side quest)."""
    _undone.add(turn_id)
    if len(_undone) > 1000:
        _undone.clear()
        _undone.add(turn_id)
    fx = _turn_effects.pop(turn_id, None)
    if not fx:
        return
    try:
        if fx.get("breakdown_id"):
            service.dismiss_breakdown(fx["user_id"], fx["breakdown_id"], db_path)
        if fx.get("side_quest_id"):
            q = service.ledger.get_side_quest(fx["user_id"], fx["side_quest_id"], db_path)
            if q and q["status"] == "pending":
                service.reject_side_quest(fx["user_id"], fx["side_quest_id"], db_path)
    except Exception as e:
        logger.warning("game detector undo failed: %s", type(e).__name__)

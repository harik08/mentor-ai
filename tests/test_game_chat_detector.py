"""tests/test_game_chat_detector.py — chat breakdown / side-quest detection and mentor prompt context."""
import asyncio
import json
from unittest.mock import AsyncMock

import pytest

from app.accountability import store, tracker
from app.game import chat_detector as cd
from app.game import ledger, service
from app.prompts.dynamic_prompt import generate_dynamic_prompt

USER = 12345
DAY = "2026-11-26"


@pytest.fixture
def db(temp_db, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", temp_db.db_path)
    monkeypatch.setattr(tracker, "accountability_day", lambda now=None: DAY)
    cd._turn_effects.clear()
    cd._undone.clear()
    return temp_db


def llm(monkeypatch, payload):
    mock = AsyncMock(return_value=payload if isinstance(payload, str) else json.dumps(payload))
    monkeypatch.setattr(cd.llm_router, "get_response", mock)
    return mock


def verdict(breakdown=None, quest=None):
    return {"breakdown": {"is_breakdown": bool(breakdown), "intensity": breakdown or 1, "summary": "had a breakdown"},
            "side_quest": {"is_accomplishment": bool(quest), "title": quest or "", "stat": "str" if quest else None}}


# -- prefilter ---------------------------------------------------------
@pytest.mark.parametrize("text", [
    "I broke down today", "had a panic attack at work", "I relapsed last night", "everything is falling apart",
    "I can't do this anymore", "I'm so overwhelmed", "I keep spiralling", "was crying all day",
    "I gave up on everything"])
def test_prefilter_breakdown_positive(text):
    assert cd.prefilter(text)["breakdown"]


@pytest.mark.parametrize("text", [
    "I went to the gym", "I finished my report", "Just got back from a run", "I cooked dinner and cleaned the kitchen",
    "I meditated for ten minutes", "i read two chapters", "I called my mom"])
def test_prefilter_accomplishment_positive(text):
    assert cd.prefilter(text)["accomplishment"]


@pytest.mark.parametrize("text", [
    "What is the capital of France?", "Tell me about stoicism", "I'm a bit tired today", "How do I fix a bug in python"])
def test_prefilter_negative(text):
    assert cd.prefilter(text) == {"breakdown": False, "accomplishment": False}


# -- parsing -----------------------------------------------------------
def test_parse_valid_and_fenced_json():
    raw = "```json\n" + json.dumps(verdict(breakdown=3, quest="Went for a run")) + "\n```"
    out = cd.parse_classification(raw)
    assert out["breakdown"]["intensity"] == 3
    assert out["side_quest"] == {"title": "Went for a run", "stat": "str"}


@pytest.mark.parametrize("raw", [None, "", "not json", "[1,2]", "{}", '{"breakdown": "yes"}', 42])
def test_parse_garbage_yields_nothing(raw):
    assert cd.parse_classification(raw) == {"breakdown": None, "side_quest": None}


def test_parse_clamps_and_rejects_bad_fields():
    out = cd.parse_classification({"breakdown": {"is_breakdown": True, "intensity": 9, "summary": 5},
                                   "side_quest": {"is_accomplishment": True, "title": "Run", "stat": "zzz"}})
    assert out["breakdown"] == {"intensity": 3, "summary": ""}
    assert out["side_quest"]["stat"] is None
    assert cd.parse_classification({"side_quest": {"is_accomplishment": True, "title": " "}})["side_quest"] is None
    assert cd.parse_classification({"breakdown": {"is_breakdown": "true"}})["breakdown"] is None


def test_fuzzy_tracked_match():
    assert cd.matches_tracked("Went to the gym", ["Gym"])
    assert cd.matches_tracked("morning meditation", ["Meditation"])
    assert not cd.matches_tracked("Cooked dinner", ["Gym", "Read"])


# -- detection flow ----------------------------------------------------
async def test_no_llm_call_when_prefilter_misses(db, monkeypatch):
    mock = llm(monkeypatch, verdict())
    res = await cd.detect_and_record(USER, "What is the weather like?", db.db_path)
    assert res["breakdown_id"] is None and res["side_quest_id"] is None
    mock.assert_not_called()
    assert cd.start_for_turn(USER, "t0", "tell me a joke", db.db_path) is None


async def test_breakdown_logged_once_per_day(db, monkeypatch):
    llm(monkeypatch, verdict(breakdown=2))
    first = await cd.detect_and_record(USER, "I broke down today", db.db_path)
    second = await cd.detect_and_record(USER, "I had a panic attack again", db.db_path)
    assert first["breakdown_id"] and second["breakdown_id"] is None
    rows = ledger.list_breakdowns(USER, status="active", game_day=DAY, db_path=db.db_path)
    assert len(rows) == 1 and rows[0]["source"] == "mentor"


async def test_side_quest_created_pending(db, monkeypatch):
    llm(monkeypatch, verdict(quest="Cooked a healthy dinner"))
    res = await cd.detect_and_record(USER, "I cooked dinner tonight", db.db_path)
    assert res["side_quest_id"]
    pending = service.list_side_quests(USER, "pending", db.db_path)
    assert [q["title"] for q in pending] == ["Cooked a healthy dinner"]
    again = await cd.detect_and_record(USER, "I cooked dinner tonight", db.db_path)
    assert again["side_quest_id"] is None


async def test_no_side_quest_for_tracked_commitment(db, monkeypatch):
    store.create_commitment(USER, "Gym", start_date="2026-11-01")
    mock = llm(monkeypatch, verdict(quest="Went to the gym"))
    res = await cd.detect_and_record(USER, "I went to the gym", db.db_path)
    assert res["side_quest_id"] is None
    assert "Gym" in mock.call_args.kwargs["user_message"]
    assert service.list_side_quests(USER, "pending", db.db_path) == []


async def test_failures_are_swallowed(db, monkeypatch):
    monkeypatch.setattr(cd.llm_router, "get_response", AsyncMock(side_effect=RuntimeError("boom")))
    res = await cd.detect_and_record(USER, "I broke down and I went for a run", db.db_path)
    assert res == {"breakdown_id": None, "side_quest_id": None, "side_quest_title": None}
    llm(monkeypatch, "total garbage")
    assert (await cd.detect_and_record(USER, "I broke down", db.db_path))["breakdown_id"] is None
    llm(monkeypatch, verdict(breakdown=1, quest="Run"))

    def explode(*a, **k):
        raise RuntimeError("db")
    monkeypatch.setattr(service, "log_breakdown", explode)
    assert (await cd.detect_and_record(USER, "I broke down", db.db_path))["breakdown_id"] is None


async def test_classifier_timeout_is_swallowed(db, monkeypatch):

    async def slow(**_):
        await asyncio.sleep(5)
    monkeypatch.setattr(cd.llm_router, "get_response", slow)
    monkeypatch.setattr(cd, "CLASSIFIER_TIMEOUT_SECONDS", 0.05)
    assert (await cd.detect_and_record(USER, "I broke down", db.db_path))["breakdown_id"] is None


async def test_collect_never_raises_or_blocks_long(db):
    async def slow():
        await asyncio.sleep(5)
    task = asyncio.create_task(slow())
    assert await cd.collect(task, timeout=0.05) is None
    task.cancel()
    assert await cd.collect(None) is None


# -- undo --------------------------------------------------------------
async def test_undo_turn_dismisses_breakdown_and_rejects_side_quest(db, monkeypatch):
    llm(monkeypatch, verdict(breakdown=2))
    res = await cd.collect(cd.start_for_turn(USER, "turn-a", "I broke down today", db.db_path))
    assert res["breakdown_id"]
    cd.undo_turn("turn-a", db.db_path)
    assert ledger.list_breakdowns(USER, status="active", game_day=DAY, db_path=db.db_path) == []

    llm(monkeypatch, verdict(quest="Went for a run"))
    res = await cd.collect(cd.start_for_turn(USER, "turn-b", "I went for a run", db.db_path))
    assert res["side_quest_id"]
    cd.undo_turn("turn-b", db.db_path)
    assert service.list_side_quests(USER, "pending", db.db_path) == []


async def test_undo_before_detection_finishes_leaves_nothing(db, monkeypatch):
    llm(monkeypatch, verdict(breakdown=2))
    task = cd.start_for_turn(USER, "turn-c", "I broke down today", db.db_path)
    cd.undo_turn("turn-c", db.db_path)
    await task
    assert ledger.list_breakdowns(USER, status="active", game_day=DAY, db_path=db.db_path) == []


# -- prompt ------------------------------------------------------------
def test_prompt_has_game_section_with_serious_rule(db):
    prompt = generate_dynamic_prompt(USER, db)
    assert "GAME: Lv 1 Initiate" in prompt
    assert "NEVER use game language" in prompt
    assert "higher bar" in prompt


def test_prompt_without_game_when_voice_off(db):
    service.set_preferences(USER, mentor_game_voice=False, db_path=db.db_path)
    prompt = generate_dynamic_prompt(USER, db)
    assert "[GAME]" not in prompt and "GAME:" not in prompt


def test_prompt_is_quiet_in_serious_moments(db):
    prompt = generate_dynamic_prompt(USER, db, cognitive_state={"emotional_intensity": "high",
                                                                "recommended_protocol": "recovery"})
    assert "no game language this turn" in prompt
    assert "GAME: Lv" not in prompt


def test_milestones_since_reports_level_ups_and_titles(db):
    service.get_status(USER, db.db_path)
    ledger.upsert(USER, "x:1", DAY, "task", 130, 0, "big win", db_path=db.db_path)
    note = service.milestones_since(USER, "2020-01-01T00:00:00", db.db_path)
    assert "Lv 2" in note
    assert service.milestones_since(USER, "2999-01-01T00:00:00", db.db_path) == ""
    assert service.milestones_since(USER, None, db.db_path) == ""
    assert service.milestones_since(USER, "garbage", db.db_path) == ""
    prompt = generate_dynamic_prompt(USER, db, previous_interaction_at="2020-01-01T00:00:00")
    assert "Since your last reply" in prompt

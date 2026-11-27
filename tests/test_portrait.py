"""The portrait: learned about the owner after every turn and shown before every reply."""
import json
from unittest.mock import AsyncMock, MagicMock

import app.main as main
from app.memory import portrait
from app.prompts.dynamic_prompt import generate_dynamic_prompt
from app.services.llm_service import LLMService

OWNER = 12345


def add_turn(db, session, user_text, ai_text):
    db.set_current_session(OWNER, session, "Chat")
    db.add_chat_message(session, "user", user_text)
    db.add_chat_message(session, "ai", ai_text)


def test_clean_portrait_keeps_known_sections_short_and_unique():
    cleaned = portrait.clean_portrait({
        "likes": ["Cricket", "cricket", "  ", 5, "x" * 500],
        "who_you_are": "Engineer",
        "unknown": ["ignored"],
    })
    assert set(cleaned) == set(portrait.SECTIONS)
    assert cleaned["likes"][0] == "Cricket" and len(cleaned["likes"]) == 2
    assert len(cleaned["likes"][1]) == portrait.MAX_ITEM_CHARS
    assert cleaned["who_you_are"] == ["Engineer"]


def test_owner_edits_are_saved_and_shown_to_the_mentor(temp_db):
    portrait.save_portrait(temp_db.db_path, OWNER, {"how_to_talk_to_you": ["Be blunt, no fluff"]})
    assert portrait.get_portrait(temp_db.db_path, OWNER)["portrait"]["how_to_talk_to_you"] == ["Be blunt, no fluff"]
    prompt = generate_dynamic_prompt(user_id=OWNER, memory_manager=temp_db)
    assert "[WHO YOU ARE TALKING TO" in prompt and "Be blunt, no fluff" in prompt
    assert "Before you reply, think silently" in prompt


def test_prompt_without_tracker_state_has_no_accountability_rules(temp_db):
    prompt = generate_dynamic_prompt(user_id=OWNER, memory_manager=temp_db)
    assert "ACCOUNTABILITY RULES" not in prompt
    with_packet = generate_dynamic_prompt(user_id=OWNER, memory_manager=temp_db, state_packet="[ACCOUNTABILITY STATE] x")
    assert "ACCOUNTABILITY RULES" in with_packet


async def test_learning_uses_new_messages_and_feedback_then_moves_on(temp_db, monkeypatch):
    add_turn(temp_db, "s1", "I want to become a calmer, more disciplined person", "That is a strong aim.")
    temp_db.save_feedback(OWNER, "s1", "help me plan", "Here is a 12 step framework...", "thumbs_down")
    seen = []

    async def fake(**kwargs):
        seen.append(kwargs["system_prompt"])
        return json.dumps({"who_you_want_to_become": ["Calmer and more disciplined"],
                           "what_doesnt_work": ["Long step-by-step frameworks"]})

    monkeypatch.setattr(portrait, "llm_router", MagicMock(get_response=fake))
    assert await portrait.learn(temp_db.db_path, OWNER) is True
    assert "Person: I want to become a calmer" in seen[0] and "[thumbs_down]" in seen[0]
    saved = portrait.get_portrait(temp_db.db_path, OWNER)["portrait"]
    assert saved["who_you_want_to_become"] == ["Calmer and more disciplined"]
    # Nothing new: no model call.
    assert await portrait.learn(temp_db.db_path, OWNER) is False
    assert len(seen) == 1


async def test_first_run_is_seeded_from_older_memories(temp_db, monkeypatch):
    temp_db.add_single_memory(OWNER, "stable", "Works as a software engineer")
    add_turn(temp_db, "s1", "hey", "hi")
    seen = []

    async def fake(**kwargs):
        seen.append(kwargs["system_prompt"])
        return "{}"

    monkeypatch.setattr(portrait, "llm_router", MagicMock(get_response=fake))
    await portrait.learn(temp_db.db_path, OWNER)
    assert "EARLIER NOTES" in seen[0] and "software engineer" in seen[0]


async def test_bad_model_output_keeps_the_current_portrait(temp_db, monkeypatch):
    portrait.save_portrait(temp_db.db_path, OWNER, {"likes": ["Chess"]})
    add_turn(temp_db, "s1", "I love long walks", "Nice.")
    monkeypatch.setattr(portrait, "llm_router", MagicMock(get_response=AsyncMock(return_value="not json")))
    assert await portrait.learn(temp_db.db_path, OWNER) is False
    assert portrait.get_portrait(temp_db.db_path, OWNER)["portrait"]["likes"] == ["Chess"]


async def test_owner_edit_during_learning_wins(temp_db, monkeypatch):
    add_turn(temp_db, "s1", "I like tea", "Noted.")

    async def fake(**kwargs):
        portrait.save_portrait(temp_db.db_path, OWNER, {"likes": ["Coffee, not tea"]})
        return json.dumps({"likes": ["Tea"]})

    monkeypatch.setattr(portrait, "llm_router", MagicMock(get_response=fake))
    assert await portrait.learn(temp_db.db_path, OWNER) is False
    assert portrait.get_portrait(temp_db.db_path, OWNER)["portrait"]["likes"] == ["Coffee, not tea"]


async def test_reply_asks_for_thinking_and_triggers_learning(temp_db, monkeypatch):
    monkeypatch.setattr(main, "memory_manager", temp_db)
    monkeypatch.setattr(main, "vector_memory", MagicMock())
    monkeypatch.setattr(main.settings, "REASONING_EFFORT", "low")
    learned = MagicMock()
    monkeypatch.setattr(main.portrait, "learn_in_background", learned)
    calls = []

    async def reply(**kwargs):
        calls.append(kwargs)
        yield "I hear you."

    monkeypatch.setattr(main.llm_router, "get_response_stream", reply)
    response = await main.chat_stream(main.ChatStreamRequest(session_hash="talk", turn_id="t1", message="Rough day"))
    _ = [chunk async for chunk in response.body_iterator]
    assert calls[0]["reasoning_effort"] == "low"
    learned.assert_called_once_with(temp_db.db_path, OWNER)


def test_thinking_setting_is_dropped_for_models_without_it(monkeypatch):
    monkeypatch.setattr("litellm.supports_reasoning", lambda model: model == "gemini/gemini-2.5-flash")
    args = {"messages": [], "reasoning_effort": "low"}
    assert LLMService.for_model(args, "gemini/gemini-2.5-flash")["reasoning_effort"] == "low"
    assert "reasoning_effort" not in LLMService.for_model(args, "deepseek/deepseek-chat")


async def test_owner_document_is_merged_into_the_portrait(temp_db, monkeypatch):
    portrait.save_portrait(temp_db.db_path, OWNER, {"likes": ["Chess"]})
    seen = []

    async def fake(**kwargs):
        seen.append(kwargs["system_prompt"])
        return json.dumps({"likes": ["Chess", "Mountains"], "important_people": ["Ben: co-founder of Habrix"]})

    monkeypatch.setattr(portrait, "llm_router", MagicMock(get_response=fake))
    saved = await portrait.import_document(temp_db.db_path, OWNER, "Building Habrix with Ben. Loves mountains.", source="recap.md")
    assert "Building Habrix with Ben" in seen[0] and '"Chess"' in seen[0]
    assert saved["important_people"] == ["Ben: co-founder of Habrix"]
    assert portrait.get_portrait(temp_db.db_path, OWNER)["portrait"]["likes"] == ["Chess", "Mountains"]


async def test_unusable_import_changes_nothing(temp_db, monkeypatch):
    import pytest
    portrait.save_portrait(temp_db.db_path, OWNER, {"likes": ["Chess"]})
    monkeypatch.setattr(portrait, "llm_router", MagicMock(get_response=AsyncMock(return_value="{}")))
    with pytest.raises(ValueError):
        await portrait.import_document(temp_db.db_path, OWNER, "text")
    assert portrait.get_portrait(temp_db.db_path, OWNER)["portrait"]["likes"] == ["Chess"]


def test_mentor_sees_todays_list_and_goals_as_conversation_material(temp_db):
    from app.accountability import store
    assert "TODAY'S LIST" not in generate_dynamic_prompt(user_id=OWNER, memory_manager=temp_db)
    store.create_commitment(user_id=OWNER, title="Gym", kind="habit", schedule_json='{"freq":"daily"}', db_path=temp_db.db_path)
    temp_db.add_user_goal(OWNER, "Sleep before 1 AM", "Health")
    prompt = generate_dynamic_prompt(user_id=OWNER, memory_manager=temp_db)
    assert "Gym: not ticked yet" in prompt and "Sleep before 1 AM" in prompt
    assert "never open with it" in prompt

"""Action intent is separate from verified database success."""
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

import app.main as main
import app.routers.task_router as tasks
from app.services.cognitive_analyzer import prepare_actions
from app.services.task_service import TaskService


@pytest.mark.parametrize("text,quote,flag,expected", [
    ("Remind me to stretch tomorrow at 9", "Remind me to stretch tomorrow at 9", True, True),
    ("Please add a goal to learn Python", "Please add a goal to learn Python", True, True),
    ("I wish I learned Python", "I wish I learned Python", True, False),
    ("Don't remind me to stretch tomorrow at 9", "remind me to stretch tomorrow at 9", True, False),
    ('An example is "remind me to stretch tomorrow at 9"', "remind me to stretch tomorrow at 9", True, False),
    ("Remind me to stretch tomorrow at 9", "Remind me to stretch tomorrow at 9", "true", False),
    ("Remind me to stretch tomorrow at 9", "Remind me to run tomorrow at 9", True, False),
    ("yes", "yes", True, False),
])
def test_grounded_request_gate_rejects_inferences_and_untrusted_success(text, quote, flag, expected):
    key = "suggested_action_bridge" if "goal" in text or "Python" in text or text == "yes" else "extracted_task"
    state = {key: {"title": "Stretch", "schedule_time": "2026-10-08 09:00:00", "suggested_goal_title": "Python", "auto_execute": flag,
                   "request_quote": quote, "auto_executed": True, "task_id": 100, "goal_id": 100}}
    prepare_actions(state, text)
    assert state[key]["auto_execute"] is expected
    assert state[key]["auto_executed"] is False
    assert "task_id" not in state[key] and "goal_id" not in state[key]


def test_malformed_actions_and_inferred_directives_cannot_write():
    state = {"extracted_task": "remind me", "suggested_action_bridge": {"suggested_goal_title": 3},
             "extracted_directive": {"directive": "Work harder", "auto_execute": True, "request_quote": "I feel stuck"}}
    prepare_actions(state, "I feel stuck")
    assert all(value is None for value in state.values())


def test_missing_time_does_not_create_an_invented_reminder():
    state = {"extracted_task": {"title": "Stretch", "schedule_time": "2026-10-08 09:00:00", "auto_execute": True, "request_quote": "Remind me to stretch"}}
    prepare_actions(state, "Remind me to stretch")
    assert state["extracted_task"] is None


def test_reminder_validation_and_concurrent_retry_share_one_row(temp_db):
    service = TaskService(temp_db.db_path)
    with ThreadPoolExecutor(max_workers=2) as executor:
        ids = list(executor.map(lambda _: service.create_task(1, "Stretch", "2026-10-08T03:30:00Z", action_key="turn:x:task"), range(2)))
    assert ids[0] == ids[1] > 0
    reminders = service.get_tasks(1)
    assert len(reminders) == 1
    assert reminders[0]["schedule_time"] == "2026-10-08 09:00:00"
    for title, time, cron in [("", "2026-10-08 09:00:00", ""), ("Stretch", "09:00", ""), ("Stretch", "2026-10-08 09:00:00", "0 9 * * *")]:
        with pytest.raises(ValueError):
            service.create_task(1, title, time, cron_expression=cron)
    assert len(service.get_tasks(1)) == 1


async def test_failed_task_write_is_an_http_error_not_a_negative_success_id(temp_db, monkeypatch):
    service = TaskService(temp_db.db_path)
    monkeypatch.setattr(tasks, "task_service", service)
    with sqlite3.connect(temp_db.db_path) as conn:
        conn.execute("DROP TABLE scheduled_tasks")
    with pytest.raises(HTTPException) as error:
        await tasks.create_task(tasks.TaskCreateRequest(title="Stretch", schedule_time="2026-10-08 09:00:00"))
    assert error.value.status_code == 500


@pytest.mark.parametrize("case", ["explicit", "inferred", "failed"])
async def test_chat_records_actual_action_results_and_gives_them_to_reply_model(temp_db, monkeypatch, case):
    text = "Remind me to stretch tomorrow at 9" if case != "inferred" else "I keep forgetting to stretch, maybe a reminder at 9 would help"
    state = {"extracted_task": {"title": "Stretch", "schedule_time": "2026-10-08 09:00:00",
                               "auto_execute": True, "request_quote": text}}
    monkeypatch.setattr(main, "memory_manager", temp_db)
    monkeypatch.setattr(main, "vector_memory", MagicMock())
    monkeypatch.setattr(main.settings, "ACC_ENABLED", False)
    monkeypatch.setattr(main.CognitiveAnalyzer, "analyze_state", AsyncMock(return_value=state))
    if case == "failed":
        monkeypatch.setattr(TaskService, "create_task", MagicMock(side_effect=sqlite3.OperationalError("write failed")))
    prompts = []

    async def reply(**kwargs):
        prompts.append(kwargs["system_prompt"])
        yield "Short reply."

    monkeypatch.setattr(main.llm_router, "get_response_stream", reply)
    response = await main.chat_stream(main.ChatStreamRequest(session_hash="chat", turn_id="action", message=text))
    chunks = [chunk async for chunk in response.body_iterator]
    message = temp_db.get_session_history("chat")[-1]
    saved = case == "explicit"
    assert message["task_status"] == ("scheduled" if saved else "pending")
    assert message["task_proposal"]["auto_executed"] is saved
    assert len(TaskService(temp_db.db_path).get_tasks(12345)) == int(saved)
    assert "Only auto_executed=true" in prompts[0]
    assert '[TASK_PROPOSAL]' in ''.join(chunks)
    if case == "failed":
        assert "could not be saved" in prompts[0]


async def test_goal_approval_uses_existing_endpoint_and_normalized_dedup(temp_db, monkeypatch):
    monkeypatch.setattr(main, "memory_manager", temp_db)
    req = main.GoalCreateRequest(title="  Learn Python  ", category="General", timeline="long-term")
    first = await main.add_goal(req)
    second = await main.add_goal(main.GoalCreateRequest(title="learn python", category="General"))
    assert first["goal_id"] == second["goal_id"] > 0
    goals = temp_db.get_user_goals(12345)
    assert len(goals) == 1 and goals[0]["category"] == "Long-Term Aspiration"


async def test_status_update_uses_the_turn_not_a_shifted_history_index(temp_db, monkeypatch):
    monkeypatch.setattr(main, "memory_manager", temp_db)
    temp_db.start_chat_turn("chat", "proposal")
    temp_db.add_chat_message("chat", "user", "Question", turn_id="proposal")
    message_id = temp_db.add_chat_message("chat", "ai", "Proposal", task_status="pending", turn_id="proposal")
    temp_db.add_chat_message("chat", "ai", "Independent check-in", task_status="pending_checkin")
    await main.update_message_status(main.MessageStatusUpdateRequest(session_hash="chat", turn_id="proposal", message_index=2, task_status="scheduled"))
    assert temp_db.get_message_by_id(message_id)["task_status"] == "scheduled"
    assert temp_db.get_session_history("chat")[-1]["task_status"] == "pending_checkin"

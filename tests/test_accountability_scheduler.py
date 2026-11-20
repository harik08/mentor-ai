"""
tests/test_accountability_scheduler.py — Tests for Proactive Mentoring Scheduler v2 (Phase P9).
Tests event dispatching, rate limits, quiet hours, severity levels, and LLM isolation.
"""
import pytest
import asyncio
from unittest.mock import AsyncMock, patch, MagicMock
from datetime import datetime, time

from app.accountability import store, tracker, engine, events
from app.accountability.models import AccountabilityState
from app.scheduler import accountability_scheduler
from app.services.task_service import TaskService
from app.config.settings import settings


@pytest.mark.asyncio
async def test_dispatch_rate_limit(temp_db, monkeypatch):
    """With ACC_MAX_PROACTIVE_PER_DAY=1 and multiple events, exactly 1 is dispatched and rest are suppressed."""
    monkeypatch.setattr(settings, "ACC_MAX_PROACTIVE_PER_DAY", 1)
    monkeypatch.setattr(accountability_scheduler, "proactive_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(accountability_scheduler, "is_quiet_hours", lambda *args, **kwargs: False)
    
    user_id = 901
    mock_push = AsyncMock(return_value=1)
    monkeypatch.setattr(accountability_scheduler, "send_push_notification", mock_push)

    # Insert 3 severity-3 events
    ev_list = [
        {"event_type": "due_today", "severity": 3, "subject_type": "instance", "subject_id": 1, "payload": {"title": "Task A"}, "dedupe_key": "due:1"},
        {"event_type": "due_today", "severity": 3, "subject_type": "instance", "subject_id": 2, "payload": {"title": "Task B"}, "dedupe_key": "due:2"},
        {"event_type": "due_today", "severity": 3, "subject_type": "instance", "subject_id": 3, "payload": {"title": "Task C"}, "dedupe_key": "due:3"},
    ]
    events.persist_events(user_id, ev_list, db_path=temp_db.db_path)
    
    state = AccountabilityState(date="2026-08-25")
    task_svc = TaskService(db_path=temp_db.db_path)
    
    await accountability_scheduler.dispatch_events(
        user_id=user_id,
        detected_events=ev_list,
        state=state,
        memory_manager=temp_db,
        task_service=task_svc,
        db_path=temp_db.db_path
    )
    
    # Exactly 1 push sent
    assert mock_push.call_count == 1
    
    # Handled count is 1, suppressed count is 2
    handled = store.list_events(user_id, status="handled", db_path=temp_db.db_path)
    suppressed = store.list_events(user_id, status="suppressed", db_path=temp_db.db_path)
    assert len(handled) == 1
    assert len(suppressed) == 2


@pytest.mark.asyncio
async def test_dispatch_quiet_hours_suppression(temp_db, monkeypatch):
    """During quiet hours, 0 pushes are sent and events become suppressed."""
    monkeypatch.setattr(accountability_scheduler, "proactive_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(accountability_scheduler, "is_quiet_hours", lambda *args, **kwargs: True)
    
    user_id = 902
    mock_push = AsyncMock(return_value=1)
    monkeypatch.setattr(accountability_scheduler, "send_push_notification", mock_push)
    
    ev_list = [
        {"event_type": "due_today", "severity": 3, "subject_type": "instance", "subject_id": 10, "payload": {"title": "Task X"}, "dedupe_key": "due:10"}
    ]
    events.persist_events(user_id, ev_list, db_path=temp_db.db_path)
    
    state = AccountabilityState(date="2026-08-25")
    task_svc = TaskService(db_path=temp_db.db_path)
    
    await accountability_scheduler.dispatch_events(
        user_id=user_id,
        detected_events=ev_list,
        state=state,
        memory_manager=temp_db,
        task_service=task_svc,
        db_path=temp_db.db_path
    )
    
    assert mock_push.call_count == 0
    suppressed = store.list_events(user_id, status="suppressed", db_path=temp_db.db_path)
    assert len(suppressed) == 1


@pytest.mark.asyncio
async def test_severity_3_and_2_never_call_llm(temp_db, monkeypatch):
    """Severity 2 and 3 events send templated push and never invoke the LLM router."""
    monkeypatch.setattr(accountability_scheduler, "proactive_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(accountability_scheduler, "is_quiet_hours", lambda *args, **kwargs: False)
    monkeypatch.setattr(settings, "ACC_MAX_PROACTIVE_PER_DAY", 10)
    
    mock_llm = AsyncMock()
    monkeypatch.setattr(accountability_scheduler.llm_router, "get_response", mock_llm)
    monkeypatch.setattr(accountability_scheduler, "send_push_notification", AsyncMock(return_value=1))
    
    user_id = 903
    ev_list = [
        {"event_type": "due_today", "severity": 3, "subject_type": "instance", "subject_id": 20, "payload": {"title": "Workout"}, "dedupe_key": "due:20"},
        {"event_type": "deadline_approaching", "severity": 2, "subject_type": "commitment", "subject_id": 21, "payload": {"title": "Taxes", "deadline_date": "2026-08-27"}, "dedupe_key": "dl:21"}
    ]
    events.persist_events(user_id, ev_list, db_path=temp_db.db_path)
    
    state = AccountabilityState(date="2026-08-25")
    task_svc = TaskService(db_path=temp_db.db_path)
    
    await accountability_scheduler.dispatch_events(
        user_id=user_id,
        detected_events=ev_list,
        state=state,
        memory_manager=temp_db,
        task_service=task_svc,
        db_path=temp_db.db_path
    )
    
    # LLM was never called!
    assert mock_llm.call_count == 0


@pytest.mark.asyncio
async def test_severity_1_calls_llm_with_state_packet_only(temp_db, monkeypatch):
    """Severity 1 critical event invokes LLM with only the state packet + event details."""
    monkeypatch.setattr(accountability_scheduler, "proactive_allowed", lambda *args, **kwargs: True)
    monkeypatch.setattr(accountability_scheduler, "is_quiet_hours", lambda *args, **kwargs: False)
    monkeypatch.setattr(settings, "ACC_MAX_PROACTIVE_PER_DAY", 10)
    
    mock_llm = AsyncMock(return_value="You missed the gym 3 times this week. What happened?")
    monkeypatch.setattr(accountability_scheduler.llm_router, "get_response", mock_llm)
    monkeypatch.setattr(accountability_scheduler, "send_push_notification", AsyncMock(return_value=1))
    
    user_id = 904
    ev_list = [
        {"event_type": "repeated_miss", "severity": 1, "subject_type": "commitment", "subject_id": 30, "payload": {"title": "Gym", "miss_count": 3}, "dedupe_key": "rep:30"}
    ]
    events.persist_events(user_id, ev_list, db_path=temp_db.db_path)
    
    state = AccountabilityState(date="2026-08-25", repeated_failures=[{"title": "Gym", "miss_count": 3}])
    task_svc = TaskService(db_path=temp_db.db_path)
    
    await accountability_scheduler.dispatch_events(
        user_id=user_id,
        detected_events=ev_list,
        state=state,
        memory_manager=temp_db,
        task_service=task_svc,
        db_path=temp_db.db_path
    )
    
    # LLM was called exactly once
    assert mock_llm.call_count == 1
    call_args = mock_llm.call_args
    # chat_history passed to LLM must be empty (isolated turn)
    assert call_args.kwargs.get("chat_history") == []
    # system_prompt contains state packet and event
    sys_p = call_args.kwargs.get("system_prompt")
    assert "[ACCOUNTABILITY STATE" in sys_p
    assert "CRITICAL EVENT: repeated_miss" in sys_p
    
    # Message was appended to main chat
    main_history = temp_db.get_session_history(f"main_chat_{user_id}")
    assert len(main_history) == 1
    assert "You missed the gym" in main_history[0]["content"]


def test_d4_mark_notified_leaves_uncompleted(temp_db):
    """mark_notified sets status='awaiting_confirmation' and leaves is_completed=0."""
    task_svc = TaskService(db_path=temp_db.db_path)
    task_id = task_svc.create_task(user_id=905, title="Write unit tests", schedule_time="2026-10-07 10:00:00")
    
    # Mark notified
    task_svc.mark_notified(task_id)
    
    tasks = task_svc.get_tasks(user_id=905)
    t = next(x for x in tasks if x["id"] == task_id)
    assert t["is_completed"] == 0
    assert t["status"] == "awaiting_confirmation"
    assert t["notified_at"] is not None

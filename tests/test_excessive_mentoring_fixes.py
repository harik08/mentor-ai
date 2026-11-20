"""
tests/test_excessive_mentoring_fixes.py — Regression tests verifying fixes for excessive mentoring messages.
"""
import pytest
from unittest.mock import AsyncMock, patch
from datetime import datetime, timedelta

from app.services.task_service import TaskService
from app.scheduler import proactive_intervention_scheduler
from app.prompts.dynamic_prompt import generate_dynamic_prompt
from app.config.settings import settings
from app.utils.tz import now_ist_naive


def test_get_due_tasks_not_repeated_after_notified(temp_db):
    """Verifies that once a task is marked as notified, get_due_tasks() will not return it again."""
    task_svc = TaskService(db_path=temp_db.db_path)
    user_id = 999
    
    # Create a task scheduled in the past
    past_time = (now_ist_naive() - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
    task_id = task_svc.create_task(user_id=user_id, title="Test Task", schedule_time=past_time)
    
    # 1. It is due
    due = task_svc.get_due_tasks()
    assert any(t["id"] == task_id for t in due)
    
    # 2. Mark notified (Fix D4 - status='awaiting_confirmation', is_completed remains 0)
    task_svc.mark_notified(task_id)
    
    # 3. Next tick: get_due_tasks MUST NOT return this task again
    due_after = task_svc.get_due_tasks()
    assert not any(t["id"] == task_id for t in due_after)
    
    # 4. A valid postponement is not due until its new time arrives.
    future = now_ist_naive() + timedelta(minutes=10)
    task_svc.postpone_task(task_id, "Need more time", future.strftime("%Y-%m-%d %H:%M:%S"))
    assert not any(t["id"] == task_id for t in task_svc.get_due_tasks())
    with patch('app.utils.temporal_context.get_ist_now', return_value=future + timedelta(minutes=1)):
        due_postponed = task_svc.get_due_tasks()
    assert any(t["id"] == task_id for t in due_postponed)


@pytest.mark.asyncio
async def test_proactive_scheduler_disabled_flag(temp_db, monkeypatch):
    """When settings.ACC_PROACTIVE_ENABLED is False, no interventions run."""
    monkeypatch.setattr(settings, "ACC_PROACTIVE_ENABLED", False)
    mock_briefing = AsyncMock()
    monkeypatch.setattr(proactive_intervention_scheduler, "generate_daily_briefing", mock_briefing)
    
    task_svc = TaskService(db_path=temp_db.db_path)
    await proactive_intervention_scheduler.process_proactive_interventions(temp_db, task_svc)
    
    assert mock_briefing.call_count == 0


@pytest.mark.asyncio
async def test_proactive_scheduler_max_daily_limit(temp_db, monkeypatch):
    """When daily limit is reached, proactive interventions are skipped."""
    monkeypatch.setattr(settings, "ACC_PROACTIVE_ENABLED", True)
    monkeypatch.setattr(settings, "ACC_MAX_PROACTIVE_PER_DAY", 1)
    monkeypatch.setattr(proactive_intervention_scheduler, "is_quiet_hours", lambda *args, **kwargs: False)
    
    mock_llm = AsyncMock(return_value="Directive check")
    monkeypatch.setattr(proactive_intervention_scheduler.llm_router, "get_response", mock_llm)
    
    from app.accountability import store as acc_store
    monkeypatch.setattr(proactive_intervention_scheduler, "proactive_allowed", lambda *args, **kwargs: False)
    
    mock_briefing = AsyncMock()
    monkeypatch.setattr(proactive_intervention_scheduler, "generate_daily_briefing", mock_briefing)
    
    task_svc = TaskService(db_path=temp_db.db_path)
    await proactive_intervention_scheduler.process_proactive_interventions(temp_db, task_svc)
    
    assert mock_briefing.call_count == 0
    assert mock_llm.call_count == 0


def test_dynamic_prompt_reentry_guard(temp_db, monkeypatch):
    """[RE-ENTRY] should only trigger on opening turns (history turns <= 1), never during ongoing conversation."""
    from app.accountability import store as acc_store
    old_time = (now_ist_naive() - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S")
    monkeypatch.setattr(acc_store, "get_last_user_message_at", lambda uid, **kwargs: old_time)
    
    # 1. Opening turn (history turns <= 1): RE-ENTRY is included
    prompt_opening = generate_dynamic_prompt(
        user_id=12345,
        memory_manager=temp_db,
        per_chat_history=[{"role": "user", "content": "hello"}]
    )
    assert "[RE-ENTRY:" in prompt_opening
    
    # 2. Ongoing turn (history turns > 1): RE-ENTRY MUST NOT be included
    prompt_ongoing = generate_dynamic_prompt(
        user_id=12345,
        memory_manager=temp_db,
        per_chat_history=[
            {"role": "user", "content": "hello"},
            {"role": "ai", "content": "hi"},
            {"role": "user", "content": "how does python asyncio work?"}
        ]
    )
    assert "[RE-ENTRY:" not in prompt_ongoing

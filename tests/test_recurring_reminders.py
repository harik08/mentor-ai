import json
import sqlite3
from datetime import datetime
from unittest.mock import AsyncMock, patch
from app.services.task_service import TaskService
from app.accountability import tracker
from app.scheduler.task_scheduler import process_due_commitments, process_due_tasks


async def test_recurring_request_has_one_schedule_and_retries_failed_push(temp_db):
    service = TaskService(temp_db.db_path)
    saved = service.create_reminder(12345, 'Exercise', '2026-10-08 09:00:00', cron_expression='0 9 * * 1-5', action_key='turn:repeat')
    repeated = service.create_reminder(12345, 'Exercise changed', '2026-10-09 10:00:00', cron_expression='0 10 * * *', action_key='turn:repeat')
    assert saved['commitment_id'] == repeated['commitment_id']
    assert saved == repeated  # retries describe the stored schedule, not newly inferred details
    assert service.get_tasks(12345) == []
    assert tracker.materialize_day(12345, '2026-10-08', temp_db.db_path) == 1
    temp_db.set_user_notification_prefs(12345, {'proactive_paused': True})
    with patch('app.utils.tz.now_ist_naive', return_value=datetime(2026, 10, 8, 8)), patch('app.scheduler.task_scheduler.send_push', new=AsyncMock(return_value=0)) as push:
        await process_due_commitments(service, temp_db)
        push.assert_not_awaited()
    with patch('app.utils.tz.now_ist_naive', return_value=datetime(2026, 10, 8, 10)), patch('app.scheduler.task_scheduler.send_push', new=AsyncMock(side_effect=[0, 1])) as push:
        await process_due_commitments(service, temp_db)
        await process_due_commitments(service, temp_db)
        await process_due_commitments(service, temp_db)
        assert push.await_count == 2
        assert not push.call_args.kwargs.get('proactive')
    item = tracker.get_day_view(12345, '2026-10-08', temp_db.db_path)['items'][0]
    assert item['status'] == 'pending' and item['notified_at']
    tracker.record_status(item['instance_id'], 'done', recorded_by='user', db_path=temp_db.db_path)
    assert tracker.get_day_view(12345, '2026-10-08', temp_db.db_path)['items'][0]['status'] == 'done'


async def test_one_time_push_failure_reuses_in_app_reply_instead_of_regenerating(temp_db):
    service = TaskService(temp_db.db_path)
    task_id = service.create_task(12345, 'Stretch', '2026-10-08 09:00:00')
    with patch('app.utils.temporal_context.get_ist_now', return_value=datetime(2026, 10, 8, 10)), patch('app.scheduler.task_scheduler.is_quiet_hours', return_value=False), patch('app.scheduler.task_scheduler.llm_router.get_response', new=AsyncMock(return_value='Time to stretch.')) as model, patch('app.scheduler.task_scheduler.send_push', new=AsyncMock(side_effect=[0, 1])):
        await process_due_tasks(service, temp_db)
        assert not service.get_tasks(12345)[0]['notified_at']
        await process_due_tasks(service, temp_db)
        assert service.get_tasks(12345)[0]['notified_at']
        model.assert_awaited_once()
    messages = temp_db.get_session_history('main_chat_12345')
    assert len(messages) == 1 and messages[0]['task_status'] == 'pending_checkin'
    assert json.loads(json.dumps(messages[0]['task_proposal']))['task_id'] == task_id


def test_completion_button_saves_owned_reminder_and_message_atomically(temp_db):
    service = TaskService(temp_db.db_path)
    task_id = service.create_task(12345, 'Stretch', '2026-10-08 09:00:00')
    service.save_reminder_message(service.get_tasks(12345)[0], 'main_chat_12345', 'Stretch now?', {'task_id': task_id})
    message_id = temp_db.get_session_history('main_chat_12345')[0]['id']
    import pytest
    with pytest.raises(LookupError):
        service.respond_checkin(message_id, 'Yes, completed', 999)
    service.respond_checkin(message_id, 'Yes, completed', 12345)
    service.respond_checkin(message_id, 'Not yet', 12345)  # a retry cannot undo the click
    assert service.get_tasks(12345)[0]['is_completed'] == 1
    assert temp_db.get_session_history('main_chat_12345')[0]['task_status'] == 'responded'
    with pytest.raises(LookupError):
        service.update_task_status(9999, 1)


def test_postpone_requires_future_time_and_retries_do_not_increment_twice(temp_db):
    service = TaskService(temp_db.db_path)
    task_id = service.create_task(12345,'Stretch','2026-10-08 09:00:00')
    service.save_reminder_message(service.get_tasks(12345)[0],'main_chat_12345','Stretch now?',{'task_id':task_id})
    message_id = temp_db.get_session_history('main_chat_12345')[0]['id']
    import pytest
    with pytest.raises(ValueError):
        service.respond_checkin(message_id,'Postpone',12345,'bad time')
    assert temp_db.get_session_history('main_chat_12345')[0]['task_status'] == 'pending_checkin'
    for _ in range(2):
        service.respond_checkin(message_id,'Postpone',12345,'2030-01-10T09:00')
    saved = service.get_tasks(12345)[0]
    assert saved['schedule_time'] == '2030-01-10 09:00:00'
    assert saved['postpone_count'] == 1 and saved['reminder_message_id'] is None
    assert not saved['notified_at'] and not saved['is_completed']

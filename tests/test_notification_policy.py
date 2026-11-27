import asyncio
import sqlite3
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest
from pywebpush import WebPushException
from app.memory.memory_manager import MemoryManager
from app.services import notification_service as notifications
from app.services.task_service import TaskService
from app.utils.tz import IST


def setup_push(mm, monkeypatch):
    now = datetime(2026, 10, 8, 10, 0, tzinfo=IST)
    monkeypatch.setattr(notifications, 'now_ist', lambda: now)
    # Proactive sending is off by default; these tests exercise its limits when enabled.
    monkeypatch.setattr(notifications.settings, 'ACC_PROACTIVE_ENABLED', True)
    svc = TaskService(mm.db_path)
    svc.add_push_subscription(12345, {'endpoint': 'https://push.invalid/device', 'keys': {'p256dh': 'fake', 'auth': 'fake'}})
    return svc


@pytest.mark.asyncio
async def test_pause_quota_restart_and_explicit_reminders(temp_db, monkeypatch):
    svc = setup_push(temp_db, monkeypatch)
    transport = Mock()
    monkeypatch.setattr(notifications, 'webpush', transport)
    async def send(tag, proactive=False, mm=temp_db):
        return await notifications.send_push(12345, 'Title', 'Body', tag=tag, proactive=proactive, task_service=svc, memory_manager=mm)
    temp_db.set_user_notification_prefs(12345, {'proactive_paused': True})
    restarted = MemoryManager(temp_db.db_path)
    assert restarted.get_user_notification_prefs(12345)['proactive_paused']
    assert await send('unsolicited', True, restarted) == 0
    assert await send('scheduled') == 1
    temp_db.set_user_notification_prefs(12345, {'proactive_paused': False})
    assert await send('check-in', True) == 1
    assert await send('different-check-in', True, restarted) == 0
    assert await send('scheduled') == 0  # Persisted tag dedupe survives manager restart.
    assert await send('another-scheduled') == 1
    temp_db.set_user_notification_prefs(12345, {'push_enabled': False})
    assert await send('opted-out') == 0
    assert transport.call_count == 3


@pytest.mark.asyncio
async def test_failures_do_not_consume_quota_and_dead_subscriptions_are_removed(temp_db, monkeypatch):
    svc = setup_push(temp_db, monkeypatch)
    monkeypatch.setattr(notifications, 'webpush', Mock(side_effect=WebPushException('Unavailable', response=Mock(status_code=503))))
    args = dict(user_id=12345, title='Title', body='Body', tag='check-in', proactive=True, task_service=svc, memory_manager=temp_db)
    assert await notifications.send_push(**args) == 0
    with sqlite3.connect(temp_db.db_path) as conn:
        assert conn.execute('SELECT status, devices_reached FROM push_deliveries').fetchall() == [('failed', 0)]
    monkeypatch.setattr(notifications, 'webpush', Mock())
    assert await notifications.send_push(**args) == 1
    monkeypatch.setattr(notifications, 'webpush', Mock(side_effect=WebPushException('Gone', response=Mock(status_code=410))))
    assert await notifications.send_push(**{**args, 'tag': 'explicit', 'proactive': False}) == 0
    assert svc.get_push_subscriptions(12345) == []


@pytest.mark.asyncio
async def test_concurrent_schedulers_share_one_daily_claim(temp_db, monkeypatch):
    svc = setup_push(temp_db, monkeypatch)
    transport = Mock()
    monkeypatch.setattr(notifications, 'webpush', transport)
    results = await asyncio.gather(*(notifications.send_push(12345, 'Title', 'Body', tag=tag, proactive=True, task_service=svc, memory_manager=temp_db) for tag in ('accountability', 'morning')))
    assert sorted(results) == [0, 1]
    assert transport.call_count == 1


def test_quiet_hours_use_ist_and_exclude_end_boundary(temp_db):
    assert notifications.is_quiet_hours(datetime(2026, 10, 8, 22, 0, tzinfo=IST), 12345, temp_db)
    assert notifications.is_quiet_hours(datetime(2026, 10, 8, 2, 29, tzinfo=timezone.utc), 12345, temp_db)
    assert not notifications.is_quiet_hours(datetime(2026, 10, 8, 2, 30, tzinfo=timezone.utc), 12345, temp_db)
    with pytest.raises(ValueError):
        temp_db.set_user_notification_prefs(12345, {'quiet_end': '25:00'})
    assert temp_db.get_user_notification_prefs(12345)['quiet_end'] == '08:00'


@pytest.mark.asyncio
async def test_ambiguous_proactive_claim_reserves_day_but_next_day_can_send(temp_db, monkeypatch):
    svc = setup_push(temp_db, monkeypatch)
    morning = datetime(2026, 10, 8, 8, 0, tzinfo=IST)
    with sqlite3.connect(temp_db.db_path) as conn:
        conn.execute("INSERT INTO push_deliveries (user_id, tag, proactive, status, created_at, delivery_day) VALUES (12345, 'crashed-worker', 1, 'pending', ?, '2026-10-08')", (morning.timestamp(),))
    monkeypatch.setattr(notifications, 'webpush', Mock())
    args = dict(user_id=12345, title='Title', body='Body', tag='another-check-in', proactive=True, task_service=svc, memory_manager=temp_db)
    assert await notifications.send_push(**args) == 0
    monkeypatch.setattr(notifications, 'now_ist', lambda: datetime(2026, 10, 9, 10, 0, tzinfo=IST))
    assert await notifications.send_push(**args) == 1

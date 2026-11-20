"""
tests/test_checkin_scheduler.py — Tests for background check-in nudge delivery scheduler.
"""
import pytest
from unittest.mock import patch
from datetime import datetime
from app.scheduler.checkin_scheduler import check_and_trigger_nudges
from app.services.checkin_service import CheckinService


@pytest.mark.asyncio
async def test_checkin_scheduler_delivers_morning_nudge(temp_db):
    """Test scheduler inserts a morning checkin nudge when current time matches user's waketime."""
    # Create a user with waketime 08:00
    with temp_db._get_connection() as conn:
        conn.execute('''
            INSERT INTO user_life_audit (user_id, sleep_bedtime, sleep_waketime)
            VALUES (5001, '23:30', '08:00')
        ''')

    # Mock the shared India clock to 08:00 on 2026-08-25.
    mock_now = datetime(2026, 8, 25, 8, 0, 0)
    with patch("app.scheduler.checkin_scheduler.now_ist", return_value=mock_now):
        await check_and_trigger_nudges(temp_db)

    # Verify nudge was inserted
    service = CheckinService(memory_manager=temp_db)
    status = service.get_checkin_status(5001, target_date="2026-08-25")
    assert len(status["pending_nudges"]) == 1
    assert status["pending_nudges"][0]["type"] == "morning"
    assert status["pending_nudges"][0]["scheduled_time"] == "08:00"


@pytest.mark.asyncio
async def test_after_midnight_nudges_use_the_shared_accountability_day(temp_db):
    with temp_db._get_connection() as conn:
        conn.execute("INSERT INTO user_life_audit(user_id,sleep_bedtime,sleep_waketime) VALUES (5001,'01:30','08:00')")
    with patch('app.scheduler.checkin_scheduler.now_ist', return_value=datetime(2026,8,26,0,30)), patch('app.scheduler.checkin_scheduler.proactive_allowed', return_value=False):
        await check_and_trigger_nudges(temp_db)
    with temp_db._get_connection() as conn:
        dates = conn.execute('SELECT date,nudge_type FROM checkin_nudges WHERE user_id=5001').fetchall()
    assert ('2026-08-25', 'evening') in dates
    assert all(day == '2026-08-25' for day, _ in dates)

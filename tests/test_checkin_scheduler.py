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

    # Mock now_ist() to 08:00 and today_ist() to 2026-08-25
    mock_now = datetime(2026, 8, 25, 8, 0, 0)
    mock_today = mock_now.date()
    with patch("app.scheduler.checkin_scheduler.now_ist", return_value=mock_now), \
         patch("app.scheduler.checkin_scheduler.today_ist", return_value=mock_today):
        await check_and_trigger_nudges(temp_db)

    # Verify nudge was inserted
    service = CheckinService(memory_manager=temp_db)
    status = service.get_checkin_status(5001, target_date="2026-08-25")
    assert len(status["pending_nudges"]) == 1
    assert status["pending_nudges"][0]["type"] == "morning"
    assert status["pending_nudges"][0]["scheduled_time"] == "08:00"

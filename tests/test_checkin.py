"""
tests/test_checkin.py — Tests for Daily CheckinService, streak calculation, and /api/checkin router.
"""
import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from fastapi.testclient import TestClient
from app.main import app
from app.services.checkin_service import CheckinService
from app.services.weekly_review_service import WeeklyReviewService


@pytest.fixture
def client(temp_db):
    mock_vm = MagicMock()
    mock_vm.retrieve_relevant_context.return_value = ""
    mock_vm.add_interaction.return_value = None
    with patch("app.main.memory_manager", temp_db), \
         patch("app.main.vector_memory", mock_vm), \
         patch("app.scheduler.summarization_scheduler.check_and_summarize_active_session", new=AsyncMock()):
        yield TestClient(app)


def test_save_daily_checkin_and_streak_progression(temp_db):
    """Test recording daily checkins and verifying consecutive streak increments."""
    service = CheckinService(memory_manager=temp_db)

    # Day 1: Morning check-in
    res1 = service.save_daily_checkin(
        user_id=1001,
        checkin_type="morning",
        target_date="2026-08-20",
        day_score=7,
        primary_win="Woke up on time",
        energy_level=4
    )
    assert res1["status"] == "success"

    status1 = service.get_checkin_status(1001, target_date="2026-08-20")
    assert status1["is_morning_completed"] is True
    assert status1["is_midday_completed"] is False
    assert status1["streak"]["current_streak"] == 1

    # Day 1: Evening check-in (same day should keep streak = 1, total_checkins = 2)
    service.save_daily_checkin(
        user_id=1001,
        checkin_type="evening",
        target_date="2026-08-20",
        day_score=9,
        primary_win="Shipped feature",
        tomorrow_top_priority="Refactor CSS"
    )
    status1_updated = service.get_checkin_status(1001, target_date="2026-08-20")
    assert status1_updated["is_evening_completed"] is True
    assert status1_updated["streak"]["current_streak"] == 1
    assert status1_updated["streak"]["total_checkins"] == 2

    # Day 2: Morning check-in (consecutive day increments streak to 2)
    service.save_daily_checkin(
        user_id=1001,
        checkin_type="morning",
        target_date="2026-08-21",
        day_score=8
    )
    status2 = service.get_checkin_status(1001, target_date="2026-08-21")
    assert status2["streak"]["current_streak"] == 2
    assert status2["streak"]["longest_streak"] == 2

    # Day 4: Morning check-in (skipped Day 3 -> resets streak to 1)
    service.save_daily_checkin(
        user_id=1001,
        checkin_type="morning",
        target_date="2026-08-23",
        day_score=6
    )
    status4 = service.get_checkin_status(1001, target_date="2026-08-23")
    assert status4["streak"]["current_streak"] == 1
    assert status4["streak"]["longest_streak"] == 2  # preserved previous high


def test_checkin_edits_and_backdated_entries_recompute_without_inflating(temp_db):
    service = CheckinService(temp_db)
    for day in ('2026-08-20', '2026-08-22', '2026-08-21', '2026-08-21'):
        service.save_daily_checkin(12345, 'morning', target_date=day, day_score=9)
    service.save_daily_checkin(12345, 'evening', target_date='2026-08-21', day_score=10)
    streak = service.get_checkin_status(12345, '2026-08-22')['streak']
    assert streak == {'current_streak': 3, 'longest_streak': 3, 'total_checkins': 4, 'perfect_days_count': 3}
    service.save_daily_checkin(12345, 'morning', target_date='2026-08-22', day_score=4)
    assert service.get_checkin_status(12345)['streak']['perfect_days_count'] == 2


def test_life_ticker_data_calculation(temp_db):
    """Test life ticker returns valid waking window, progress percentage, and time left."""
    service = CheckinService(memory_manager=temp_db)

    # Set up focus profile with 07:00 wake and 23:00 bedtime
    with temp_db._get_connection() as conn:
        conn.execute('''
            INSERT INTO user_life_audit (user_id, sleep_bedtime, sleep_waketime)
            VALUES (?, ?, ?)
        ''', (2001, "23:00", "07:00"))

    ticker = service.get_life_ticker_data(2001)
    assert "current_time" in ticker
    assert "progress_pct" in ticker
    assert "phase" in ticker
    assert "time_left_label" in ticker
    assert ticker["waketime"] == "07:00"
    assert ticker["bedtime"] == "23:00"
    assert ticker["total_waking_hours"] == 16.0


def test_checkin_router_endpoints(client, temp_db):
    """Test REST API routes for /api/checkin/status, /api/checkin/submit, /api/checkin/ticker."""
    # 1. Submit check-in
    submit_res = client.post("/api/checkin/submit", json={
        "user_id": 3001,
        "checkin_type": "morning",
        "target_date": "2026-08-25",
        "day_score": 8,
        "primary_win": "Cold shower & meditation",
        "energy_level": 5
    })
    assert submit_res.status_code == 200
    assert submit_res.json()["status"] == "success"

    # 2. Get status
    status_res = client.get("/api/checkin/status?user_id=3001&date=2026-08-25")
    assert status_res.status_code == 200
    status_data = status_res.json()
    assert status_data["is_morning_completed"] is True
    assert status_data["completed_checkins"]["morning"]["primary_win"] == "Cold shower & meditation"

    # 3. Get ticker
    ticker_res = client.get("/api/checkin/ticker?user_id=3001")
    assert ticker_res.status_code == 200
    assert "phase_label" in ticker_res.json()

    # 4. Get history
    history_res = client.get("/api/checkin/history?user_id=3001&days=7")
    assert history_res.status_code == 200
    assert len(history_res.json()) >= 1


def test_weekly_review_service_aggregation(temp_db):
    """Test weekly review service aggregates 7-day stats correctly."""
    checkin_svc = CheckinService(memory_manager=temp_db)
    review_svc = WeeklyReviewService(memory_manager=temp_db)

    # Populate 3 checkins in the week
    checkin_svc.save_daily_checkin(user_id=4001, checkin_type="morning", target_date="2026-08-20", day_score=8, primary_win="Win A")
    checkin_svc.save_daily_checkin(user_id=4001, checkin_type="evening", target_date="2026-08-20", day_score=9, primary_win="Win B")
    checkin_svc.save_daily_checkin(user_id=4001, checkin_type="morning", target_date="2026-08-21", day_score=7, primary_blocker="Blocker C")

    review = review_svc.generate_weekly_review(user_id=4001, end_date="2026-08-25")
    assert review["total_checkins"] == 3
    assert review["average_day_score"] == 8.0
    assert "Win A" in review["notable_wins"]
    assert "Blocker C" in review["frequent_blockers"]

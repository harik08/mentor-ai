"""
tests/test_engine.py — Tests for the Deterministic Accountability Engine (Phase P5).
Tests compute_state against empty databases and seeded 14-day fixtures.
"""
import sqlite3
import pytest
from datetime import datetime, date, timedelta
from app.accountability import store, tracker, engine
from app.accountability.models import AccountabilityState


def test_compute_state_empty_db(temp_db):
    """Empty DB returns clean state with empty lists and compliance_7d is None."""
    state = engine.compute_state(user_id=501, now_ist=datetime(2026, 8, 25, 10, 0), db_path=temp_db.db_path)
    assert isinstance(state, AccountabilityState)
    assert state.date == "2026-08-25"
    assert state.due_today == []
    assert state.completed_today == []
    assert state.missed_yesterday == []
    assert state.overdue == []
    assert state.repeated_failures == []
    assert state.streaks == []
    assert state.upcoming_deadlines == []
    assert state.stalled_goals == []
    assert state.completed_goals_recent == []
    assert state.unresolved == []
    assert state.last_checkin_hours is None
    assert state.compliance_7d is None


def test_compute_state_due_and_completed_today(temp_db):
    """due_today holds pending instances for today; completed_today holds done instances."""
    c1 = store.create_commitment(502, "Morning Run", time_of_day="07:00", db_path=temp_db.db_path)
    c2 = store.create_commitment(502, "Read 30m", time_of_day="20:00", db_path=temp_db.db_path)

    i1 = store.upsert_instance(c1, 502, "2026-08-25", "07:00", db_path=temp_db.db_path)
    i2 = store.upsert_instance(c2, 502, "2026-08-25", "20:00", db_path=temp_db.db_path)

    tracker.record_status(i1, "done", recorded_by="user", db_path=temp_db.db_path)

    state = engine.compute_state(502, now_ist=datetime(2026, 8, 25, 12, 0), db_path=temp_db.db_path)
    assert len(state.completed_today) == 1
    assert state.completed_today[0]["title"] == "Morning Run"
    assert len(state.due_today) == 1
    assert state.due_today[0]["title"] == "Read 30m"


def test_compute_state_missed_yesterday(temp_db):
    """missed_yesterday catches instances due on active_day - 1 with status='missed'."""
    c = store.create_commitment(503, "Evening Meditation", db_path=temp_db.db_path)
    i_yesterday = store.upsert_instance(c, 503, "2026-08-24", db_path=temp_db.db_path)
    store.set_instance_status(i_yesterday, status="missed", db_path=temp_db.db_path)

    state = engine.compute_state(503, now_ist=datetime(2026, 8, 25, 10, 0), db_path=temp_db.db_path)
    assert len(state.missed_yesterday) == 1
    assert state.missed_yesterday[0]["title"] == "Evening Meditation"


def test_compute_state_compliance_7d_calculation(temp_db):
    """compliance_7d = done / (done + missed), excluding skipped and unknown from both."""
    c = store.create_commitment(504, "Hydration", db_path=temp_db.db_path)

    # 3 done
    for d in ["2026-08-20", "2026-08-21", "2026-08-22"]:
        i = store.upsert_instance(c, 504, d, db_path=temp_db.db_path)
        store.set_instance_status(i, status="done", db_path=temp_db.db_path)

    # 1 missed
    i_miss = store.upsert_instance(c, 504, "2026-08-23", db_path=temp_db.db_path)
    store.set_instance_status(i_miss, status="missed", db_path=temp_db.db_path)

    # 1 skipped (should NOT count in denominator)
    i_skip = store.upsert_instance(c, 504, "2026-08-24", db_path=temp_db.db_path)
    store.set_instance_status(i_skip, status="skipped", skip_reason="travel", db_path=temp_db.db_path)

    # 1 unknown (should NOT count in denominator)
    i_unk = store.upsert_instance(c, 504, "2026-08-19", db_path=temp_db.db_path)
    store.set_instance_status(i_unk, status="unknown", db_path=temp_db.db_path)

    # 3 done / (3 done + 1 missed) = 3 / 4 = 0.75
    state = engine.compute_state(504, now_ist=datetime(2026, 8, 25, 10, 0), db_path=temp_db.db_path)
    assert state.compliance_7d == 0.75


def test_compute_state_streaks_and_repeated_failures(temp_db):
    """streaks filters >= 3; repeated_failures detects >= 3 misses in last 7 days."""
    c_streak = store.create_commitment(505, "Streak Habit", db_path=temp_db.db_path)
    store.update_commitment(c_streak, current_streak=5, longest_streak=8, db_path=temp_db.db_path)

    c_fail = store.create_commitment(505, "Failing Habit", db_path=temp_db.db_path)
    for d in ["2026-08-20", "2026-08-21", "2026-08-22"]:
        i = store.upsert_instance(c_fail, 505, d, db_path=temp_db.db_path)
        store.set_instance_status(i, status="missed", db_path=temp_db.db_path)

    state = engine.compute_state(505, now_ist=datetime(2026, 8, 25, 10, 0), db_path=temp_db.db_path)
    assert len(state.streaks) == 1
    assert state.streaks[0]["title"] == "Streak Habit"
    assert state.streaks[0]["current_streak"] == 5

    assert len(state.repeated_failures) == 1
    assert state.repeated_failures[0]["title"] == "Failing Habit"
    assert state.repeated_failures[0]["miss_count"] == 3


def test_compute_state_deadlines_and_goals(temp_db):
    """Detects upcoming deadlines (<= 3 days) and stalled goals (>= 7 days inactive)."""
    # Upcoming deadline task
    store.create_commitment(
        user_id=506,
        title="Submit Tax Report",
        kind="task",
        deadline_date="2026-08-27",
        priority=1,
        db_path=temp_db.db_path
    )

    # Goals: 1 stalled, 1 recently completed
    with sqlite3.connect(temp_db.db_path) as conn:
        conn.execute('''
            INSERT INTO user_goals (user_id, title, status, last_activity_at)
            VALUES (506, 'Learn Rust', 'active', '2026-08-10 10:00:00')
        ''')
        conn.execute('''
            INSERT INTO user_goals (user_id, title, status, updated_at)
            VALUES (506, 'Build Portfolio', 'completed', '2026-08-24 18:00:00')
        ''')
        conn.commit()

    state = engine.compute_state(506, now_ist=datetime(2026, 8, 25, 10, 0), db_path=temp_db.db_path)
    assert len(state.upcoming_deadlines) == 1
    assert state.upcoming_deadlines[0]["title"] == "Submit Tax Report"

    assert len(state.stalled_goals) == 1
    assert state.stalled_goals[0]["title"] == "Learn Rust"

    assert len(state.completed_goals_recent) == 1
    assert state.completed_goals_recent[0]["title"] == "Build Portfolio"

"""
tests/test_events.py — Tests for Event Detection and Deduplication (Phase P6).
Verifies all detector functions, severity mappings, and persistence idempotency.
"""
import pytest
from app.accountability import store, tracker, engine, events
from app.accountability.models import AccountabilityState


def test_detect_repeated_miss():
    """Detects repeated_miss with severity 1."""
    state = AccountabilityState(
        date="2026-08-25",
        repeated_failures=[{"commitment_id": 601, "title": "Gym", "miss_count": 3}]
    )
    detected = events.detect_events(user_id=1, state=state)
    assert len(detected) == 1
    ev = detected[0]
    assert ev["event_type"] == "repeated_miss"
    assert ev["severity"] == 1
    assert ev["subject_id"] == 601
    assert ev["dedupe_key"] == "repeated_miss:601:2026-08-25"


def test_detect_streak_broken():
    """Detects streak_broken with severity 1."""
    state = AccountabilityState(
        date="2026-08-25",
        missed_yesterday=[{"commitment_id": 602, "title": "Reading"}]
    )
    detected = events.detect_events(user_id=1, state=state)
    assert len(detected) == 1
    ev = detected[0]
    assert ev["event_type"] == "streak_broken"
    assert ev["severity"] == 1
    assert ev["subject_id"] == 602


def test_detect_goal_stalled():
    """Detects goal_stalled with severity 1."""
    state = AccountabilityState(
        date="2026-08-25",
        stalled_goals=[{"id": 603, "title": "Learn AI", "last_activity_at": "2026-08-10"}]
    )
    detected = events.detect_events(user_id=1, state=state)
    assert len(detected) == 1
    ev = detected[0]
    assert ev["event_type"] == "goal_stalled"
    assert ev["severity"] == 1
    assert ev["subject_id"] == 603


def test_detect_no_checkin():
    """Detects no_checkin when last_checkin_hours >= 24 with severity 1."""
    # Under 24h -> no event
    state_ok = AccountabilityState(date="2026-08-25", last_checkin_hours=12.0)
    assert len(events.detect_events(user_id=1, state=state_ok)) == 0

    # 24h or more -> fires
    state_stale = AccountabilityState(date="2026-08-25", last_checkin_hours=28.5)
    detected = events.detect_events(user_id=1, state=state_stale)
    assert len(detected) == 1
    assert detected[0]["event_type"] == "no_checkin"
    assert detected[0]["severity"] == 1


def test_detect_deadline_approaching_and_overdue():
    """Detects deadline_approaching and overdue_instance with severity 2."""
    state = AccountabilityState(
        date="2026-08-25",
        upcoming_deadlines=[{"commitment_id": 604, "title": "Submit Thesis", "deadline_date": "2026-08-27"}],
        overdue=[{"id": 701, "title": "Review PR", "due_date": "2026-08-24"}]
    )
    detected = events.detect_events(user_id=1, state=state)
    assert len(detected) == 2
    types = {e["event_type"] for e in detected}
    assert types == {"deadline_approaching", "overdue_instance"}
    for e in detected:
        assert e["severity"] == 2


def test_detect_due_today_and_streak_milestones():
    """Detects due_today and streak_milestone with severity 3."""
    state = AccountabilityState(
        date="2026-08-25",
        due_today=[{"id": 801, "title": "Hydrate", "due_time": "09:00"}],
        streaks=[{"commitment_id": 605, "title": "Meditation", "current_streak": 7}]
    )
    detected = events.detect_events(user_id=1, state=state)
    assert len(detected) == 2
    types = {e["event_type"] for e in detected}
    assert types == {"due_today", "streak_milestone"}
    for e in detected:
        assert e["severity"] == 3


def test_persist_events_deduplication(temp_db):
    """Running detect_events -> persist_events multiple times creates rows only on first call."""
    state = AccountabilityState(
        date="2026-08-25",
        repeated_failures=[{"commitment_id": 606, "title": "Gym", "miss_count": 3}],
        due_today=[{"id": 802, "title": "Workout", "due_time": "07:00"}]
    )
    detected = events.detect_events(user_id=606, state=state)
    assert len(detected) == 2

    # First persistence
    new_1 = events.persist_events(606, detected, db_path=temp_db.db_path)
    assert new_1 == 2

    # Second persistence -> 0 new
    new_2 = events.persist_events(606, detected, db_path=temp_db.db_path)
    assert new_2 == 0

    # Third persistence -> 0 new
    new_3 = events.persist_events(606, detected, db_path=temp_db.db_path)
    assert new_3 == 0

    # Stored rows count is 2
    persisted = store.list_events(606, status="new", db_path=temp_db.db_path)
    assert len(persisted) == 2

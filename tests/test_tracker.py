"""
tests/test_tracker.py — Tests for the Daily Tracker (Phase P3).
Covers materialization, day view, streak calculations, 02:00 rollover, skip confirmation friction,
and reliability contracts.
"""
import pytest
from datetime import datetime, date
from app.accountability import tracker, store
from app.memory.memory_manager import MemoryManager


def test_accountability_day_rollover():
    """Before 02:00 IST returns yesterday; at or after 02:00 IST returns today."""
    # 2026-08-26 at 01:30 AM -> belongs to 2026-08-25
    d1 = tracker.accountability_day(datetime(2026, 8, 26, 1, 30))
    assert d1 == "2026-08-25"

    # 2026-08-26 at 02:00 AM -> belongs to 2026-08-26
    d2 = tracker.accountability_day(datetime(2026, 8, 26, 2, 0))
    assert d2 == "2026-08-26"


def test_materialize_day_idempotent(temp_db):
    """materialize_day creates instances for active commitments and is idempotent."""
    c1 = store.create_commitment(201, "Habit Daily", schedule_json='{"freq":"daily"}', start_date="2026-08-25", db_path=temp_db.db_path)
    c2 = store.create_commitment(201, "Habit Inactive", schedule_json='{"freq":"daily"}', start_date="2026-08-25", db_path=temp_db.db_path)
    store.deactivate_commitment(c2, db_path=temp_db.db_path)

    # First call materializes 1 active instance
    count1 = tracker.materialize_day(201, "2026-08-25", db_path=temp_db.db_path)
    assert count1 == 1

    # Second call returns existing rows without duplicating
    count2 = tracker.materialize_day(201, "2026-08-25", db_path=temp_db.db_path)
    assert count2 == 1

    instances = store.list_instances(201, start_date="2026-08-25", end_date="2026-08-25", db_path=temp_db.db_path)
    assert len(instances) == 1


def test_get_day_view(temp_db):
    """get_day_view returns formatted items, counts, and completion rate."""
    c1 = store.create_commitment(202, "Morning Run", time_of_day="07:00", start_date="2026-08-25", db_path=temp_db.db_path)
    c2 = store.create_commitment(202, "Evening Read", time_of_day="21:00", start_date="2026-08-25", db_path=temp_db.db_path)

    # Mark c1 as done
    inst1_id = store.upsert_instance(c1, 202, "2026-08-25", "07:00", db_path=temp_db.db_path)
    tracker.record_status(inst1_id, status="done", recorded_by="user", db_path=temp_db.db_path)

    view = tracker.get_day_view(202, "2026-08-25", db_path=temp_db.db_path)
    assert view["date"] == "2026-08-25"
    assert len(view["items"]) == 2
    assert view["counts"]["total"] == 2
    assert view["counts"]["done"] == 1
    assert view["counts"]["pending"] == 1
    assert view["completion_rate"] == 0.5


def test_streak_increment_and_idempotency(temp_db):
    """Marking done increments streak once, and re-marking done does not double increment."""
    c_id = store.create_commitment(203, "Daily Code", db_path=temp_db.db_path)
    inst_id = store.upsert_instance(c_id, 203, "2026-08-25", db_path=temp_db.db_path)

    tracker.record_status(inst_id, status="done", recorded_by="user", db_path=temp_db.db_path)
    comm = store.get_commitment(c_id, db_path=temp_db.db_path)
    assert comm["current_streak"] == 1
    assert comm["longest_streak"] == 1

    # Re-recording done for same date
    tracker.record_status(inst_id, status="done", recorded_by="user", db_path=temp_db.db_path)
    comm2 = store.get_commitment(c_id, db_path=temp_db.db_path)
    assert comm2["current_streak"] == 1  # Not 2!


def test_streak_reset_on_missed(temp_db):
    """Marking missed resets current_streak to 0 while keeping longest_streak."""
    c_id = store.create_commitment(204, "Meditation", db_path=temp_db.db_path)
    store.update_commitment(c_id, current_streak=10, longest_streak=10, db_path=temp_db.db_path)

    inst_id = store.upsert_instance(c_id, 204, "2026-08-25", db_path=temp_db.db_path)
    tracker.record_status(inst_id, status="missed", recorded_by="system", db_path=temp_db.db_path)

    comm = store.get_commitment(c_id, db_path=temp_db.db_path)
    assert comm["current_streak"] == 0
    assert comm["longest_streak"] == 10


def test_streak_frozen_on_skipped(temp_db):
    """Skipping with confirmation and reason freezes current_streak (leaves unchanged)."""
    c_id = store.create_commitment(205, "Gym", db_path=temp_db.db_path)
    store.update_commitment(c_id, current_streak=5, longest_streak=8, db_path=temp_db.db_path)

    inst_id = store.upsert_instance(c_id, 205, "2026-08-25", db_path=temp_db.db_path)
    tracker.record_status(
        inst_id,
        status="skipped",
        skip_confirmed=True,
        skip_reason="rest_day",
        note="Resting muscle soreness",
        recorded_by="user",
        db_path=temp_db.db_path
    )

    comm = store.get_commitment(c_id, db_path=temp_db.db_path)
    assert comm["current_streak"] == 5  # Frozen, not reset to 0!


def test_skip_without_confirmation_or_reason_raises(temp_db):
    """Skipping without skip_confirmed or without skip_reason raises ValueError."""
    c_id = store.create_commitment(206, "Journal", db_path=temp_db.db_path)
    inst_id = store.upsert_instance(c_id, 206, "2026-08-25", db_path=temp_db.db_path)

    with pytest.raises(ValueError, match="friction flow"):
        tracker.record_status(inst_id, status="skipped", skip_confirmed=False, db_path=temp_db.db_path)

    with pytest.raises(ValueError, match="skip_reason"):
        tracker.record_status(inst_id, status="skipped", skip_confirmed=True, skip_reason="", db_path=temp_db.db_path)


def test_system_cannot_mark_done(temp_db):
    """Reliability Contract: recorded_by='system' with status='done' raises PermissionError."""
    c_id = store.create_commitment(207, "Water 3L", db_path=temp_db.db_path)
    inst_id = store.upsert_instance(c_id, 207, "2026-08-25", db_path=temp_db.db_path)

    with pytest.raises(PermissionError, match="cannot mark an instance done"):
        tracker.record_status(inst_id, status="done", recorded_by="system", db_path=temp_db.db_path)


def test_out_of_order_completion_retry_and_correction_recompute_streak(temp_db):
    c_id = store.create_commitment(12345, 'Code', db_path=temp_db.db_path)
    older = store.upsert_instance(c_id, 12345, '2026-08-25', db_path=temp_db.db_path)
    newer = store.upsert_instance(c_id, 12345, '2026-08-26', db_path=temp_db.db_path)
    for instance in (newer, older, newer):
        tracker.record_status(instance, 'done', db_path=temp_db.db_path)
    assert store.get_commitment(c_id, temp_db.db_path)['current_streak'] == 2
    tracker.record_status(older, 'missed', db_path=temp_db.db_path)
    assert store.get_commitment(c_id, temp_db.db_path)['current_streak'] == 1
    with pytest.raises(PermissionError):
        tracker.record_status(older, 'done', recorded_by='llm', db_path=temp_db.db_path)


def test_get_skip_intent_payload(temp_db):
    """get_skip_intent returns friction information including current streak and options."""
    c_id = store.create_commitment(208, "Morning Run", db_path=temp_db.db_path)
    store.update_commitment(c_id, current_streak=12, db_path=temp_db.db_path)

    inst_id = store.upsert_instance(c_id, 208, "2026-08-25", db_path=temp_db.db_path)
    payload = tracker.get_skip_intent(inst_id, db_path=temp_db.db_path)

    assert payload["instance_id"] == inst_id
    assert payload["current_streak"] == 12
    assert "12-day streak" in payload["prompt"]
    assert payload["reason_required"] is True
    assert "rest_day" in payload["options"]


def test_close_expired_instances_missed_vs_unknown(temp_db):
    """Instances past rollover become 'missed' if notified_at is set, and 'unknown' if not notified."""
    c1 = store.create_commitment(209, "Task Notified", db_path=temp_db.db_path)
    c2 = store.create_commitment(209, "Task Unnotified", db_path=temp_db.db_path)

    # Both instances were due on 2026-08-23 (yesterday relative to 2026-08-25)
    i1 = store.upsert_instance(c1, 209, "2026-08-23", db_path=temp_db.db_path)
    i2 = store.upsert_instance(c2, 209, "2026-08-23", db_path=temp_db.db_path)

    # Mark i1 notified
    store.mark_instance_notified(i1, db_path=temp_db.db_path)

    # Close expired instances at 09:00 on 2026-08-25
    closed = tracker.close_expired_instances(209, now_ist=datetime(2026, 8, 25, 9, 0), db_path=temp_db.db_path)
    assert closed == 2

    inst1 = store.get_instance(i1, db_path=temp_db.db_path)
    inst2 = store.get_instance(i2, db_path=temp_db.db_path)

    assert inst1["status"] == "missed"
    assert inst2["status"] == "unknown"


def test_late_rollover_does_not_reset_a_newer_confirmed_streak(temp_db):
    commitment = store.create_commitment(209, 'Daily code', db_path=temp_db.db_path)
    older = store.upsert_instance(commitment, 209, '2026-08-23', db_path=temp_db.db_path)
    newer = store.upsert_instance(commitment, 209, '2026-08-24', db_path=temp_db.db_path)
    store.mark_instance_notified(older, db_path=temp_db.db_path)
    tracker.record_status(newer, 'done', db_path=temp_db.db_path)
    tracker.close_expired_instances(209, datetime(2026, 8, 25, 9), temp_db.db_path)
    assert store.get_commitment(commitment, temp_db.db_path)['current_streak'] == 1

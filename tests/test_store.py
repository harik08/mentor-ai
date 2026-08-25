"""
tests/test_store.py — Tests for the Accountability Architecture repository layer (Phase P2).
"""
import pytest
import sqlite3
from datetime import date
from app.accountability import store
from app.memory.memory_manager import MemoryManager


def test_create_and_get_commitment(temp_db):
    """Creating a commitment returns an ID and get_commitment returns all fields."""
    c_id = store.create_commitment(
        user_id=101,
        title="Deep Work 2h",
        description="Focused coding with no Slack",
        kind="habit",
        schedule_json='{"freq":"weekdays"}',
        time_of_day="09:00",
        priority=1,
        db_path=temp_db.db_path
    )
    assert c_id > 0

    comm = store.get_commitment(c_id, db_path=temp_db.db_path)
    assert comm is not None
    assert comm["id"] == c_id
    assert comm["user_id"] == 101
    assert comm["title"] == "Deep Work 2h"
    assert comm["kind"] == "habit"
    assert comm["time_of_day"] == "09:00"
    assert comm["is_active"] == 1


def test_update_and_list_active_commitments(temp_db):
    """Updating fields persists changes and list_active_commitments respects user_id and active status."""
    c1 = store.create_commitment(102, "Habit 1", priority=2, db_path=temp_db.db_path)
    c2 = store.create_commitment(102, "Habit 2", priority=1, db_path=temp_db.db_path)
    c3 = store.create_commitment(999, "Other user habit", db_path=temp_db.db_path)

    # Update streak
    success = store.update_commitment(c1, current_streak=5, longest_streak=10, db_path=temp_db.db_path)
    assert success is True

    comm1 = store.get_commitment(c1, db_path=temp_db.db_path)
    assert comm1["current_streak"] == 5
    assert comm1["longest_streak"] == 10

    # List active (ordered by priority ASC)
    active = store.list_active_commitments(102, db_path=temp_db.db_path)
    assert len(active) == 2
    assert active[0]["id"] == c2  # priority 1 comes before priority 2
    assert active[1]["id"] == c1


def test_deactivate_commitment(temp_db):
    """Soft deactivation sets is_active=0 and excludes from list_active_commitments."""
    c_id = store.create_commitment(103, "Temporary Habit", db_path=temp_db.db_path)
    assert len(store.list_active_commitments(103, db_path=temp_db.db_path)) == 1

    success = store.deactivate_commitment(c_id, db_path=temp_db.db_path)
    assert success is True

    # Active list is now empty
    assert len(store.list_active_commitments(103, db_path=temp_db.db_path)) == 0

    # But still retrievable via get_commitment or include_inactive
    comm = store.get_commitment(c_id, db_path=temp_db.db_path)
    assert comm["is_active"] == 0
    all_comms = store.list_all_commitments(103, include_inactive=True, db_path=temp_db.db_path)
    assert len(all_comms) == 1


def test_upsert_instance_idempotency(temp_db):
    """Upserting an instance multiple times for the same commitment and date returns the same ID without duplicating rows."""
    c_id = store.create_commitment(104, "Daily Journal", db_path=temp_db.db_path)
    due_date = "2026-08-25"

    inst_id_1 = store.upsert_instance(c_id, 104, due_date, due_time="21:00", db_path=temp_db.db_path)
    assert inst_id_1 > 0

    inst_id_2 = store.upsert_instance(c_id, 104, due_date, due_time="21:00", db_path=temp_db.db_path)
    assert inst_id_2 == inst_id_1

    instances = store.list_instances(104, start_date=due_date, end_date=due_date, db_path=temp_db.db_path)
    assert len(instances) == 1


def test_set_instance_status_and_notified(temp_db):
    """Setting instance status and marking notified updates all metadata correctly."""
    c_id = store.create_commitment(105, "Gym", db_path=temp_db.db_path)
    inst_id = store.upsert_instance(c_id, 105, "2026-08-25", "07:00", db_path=temp_db.db_path)

    # Mark notified
    assert store.mark_instance_notified(inst_id, db_path=temp_db.db_path) is True
    inst = store.get_instance(inst_id, db_path=temp_db.db_path)
    assert inst["notified_at"] is not None
    assert inst["reminder_count"] == 1

    # Set status to done
    assert store.set_instance_status(
        inst_id,
        status="done",
        note="Hit PR on deadlift",
        recorded_by="user",
        completed_at="2026-08-25 08:15:00",
        db_path=temp_db.db_path
    ) is True

    inst = store.get_instance(inst_id, db_path=temp_db.db_path)
    assert inst["status"] == "done"
    assert inst["note"] == "Hit PR on deadlift"
    assert inst["recorded_by"] == "user"
    assert inst["completed_at"] == "2026-08-25 08:15:00"


def test_list_instances_status_filter(temp_db):
    """list_instances correctly filters by date range and status list."""
    c_id = store.create_commitment(106, "Read Book", db_path=temp_db.db_path)
    i1 = store.upsert_instance(c_id, 106, "2026-08-20", db_path=temp_db.db_path)
    i2 = store.upsert_instance(c_id, 106, "2026-08-21", db_path=temp_db.db_path)
    i3 = store.upsert_instance(c_id, 106, "2026-08-22", db_path=temp_db.db_path)

    store.set_instance_status(i1, "done", db_path=temp_db.db_path)
    store.set_instance_status(i2, "missed", db_path=temp_db.db_path)
    # i3 remains pending

    done_or_missed = store.list_instances(106, statuses=["done", "missed"], db_path=temp_db.db_path)
    assert len(done_or_missed) == 2
    assert {r["status"] for r in done_or_missed} == {"done", "missed"}


def test_insert_events_deduplication(temp_db):
    """insert_events uses dedupe_key to prevent duplicate rows."""
    events = [
        {"event_type": "repeated_miss", "severity": 1, "subject_type": "commitment", "subject_id": 42, "dedupe_key": "repeated_miss:42:2026-08-25"},
        {"event_type": "due_today", "severity": 3, "subject_type": "commitment", "subject_id": 43, "dedupe_key": "due_today:43:2026-08-25"}
    ]

    # First insert
    inserted = store.insert_events(107, events, db_path=temp_db.db_path)
    assert inserted == 2

    # Second insert with same dedupe_keys -> 0 new rows
    re_inserted = store.insert_events(107, events, db_path=temp_db.db_path)
    assert re_inserted == 0

    all_events = store.list_events(107, status="new", db_path=temp_db.db_path)
    assert len(all_events) == 2


def test_list_and_set_events_status(temp_db):
    """set_events_status changes status and handled_at."""
    events = [
        {"event_type": "streak_broken", "severity": 1, "subject_id": 1, "dedupe_key": "streak_broken:1:2026-08-25"},
        {"event_type": "no_checkin", "severity": 1, "subject_id": None, "dedupe_key": "no_checkin:2026-08-25"}
    ]
    store.insert_events(108, events, db_path=temp_db.db_path)
    new_evs = store.list_events(108, status="new", db_path=temp_db.db_path)
    assert len(new_evs) == 2

    e_ids = [e["id"] for e in new_evs]
    store.set_events_status(e_ids, "handled", db_path=temp_db.db_path)

    # Now status='new' should return 0, but list all returns 2
    assert len(store.list_events(108, status="new", db_path=temp_db.db_path)) == 0
    handled_evs = store.list_events(108, status="handled", db_path=temp_db.db_path)
    assert len(handled_evs) == 2
    assert handled_evs[0]["handled_at"] is not None


def test_get_last_user_message_at(temp_db):
    """get_last_user_message_at correctly finds the latest user message timestamp."""
    session_hash = "sess_user_msg_test"
    temp_db.add_chat_message(session_hash, "user", "First user msg")
    temp_db.add_chat_message(session_hash, "ai", "AI response")
    
    # We need a chat_sessions row linking user_id to session_hash
    with sqlite3.connect(temp_db.db_path) as conn:
        conn.execute("INSERT OR REPLACE INTO chat_sessions (session_hash, user_id, title) VALUES (?, ?, ?)", (session_hash, 109, "Chat"))
        conn.commit()

    ts = store.get_last_user_message_at(109, db_path=temp_db.db_path)
    assert ts is not None

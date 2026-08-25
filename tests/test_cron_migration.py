"""
tests/test_cron_migration.py — Tests for cron expression parser and migration logic (Phase P1).
"""
import sqlite3
import pytest
from app.accountability.cron_migration import cron_to_schedule, migrate_cron_tasks
from app.memory.memory_manager import MemoryManager


def test_cron_to_schedule_daily():
    """'30 7 * * *' converts to daily at 07:30."""
    res = cron_to_schedule("30 7 * * *")
    assert res is not None
    schedule, time_of_day = res
    assert schedule == {"freq": "daily"}
    assert time_of_day == "07:30"


def test_cron_to_schedule_weekdays():
    """'0 9 * * 1-5' converts to weekdays at 09:00."""
    res = cron_to_schedule("0 9 * * 1-5")
    assert res is not None
    schedule, time_of_day = res
    assert schedule == {"freq": "weekdays"}
    assert time_of_day == "09:00"


def test_cron_to_schedule_weekly_mwf():
    """'15 8 * * 1,3,5' converts to weekly with Monday(0), Wednesday(2), Friday(4)."""
    res = cron_to_schedule("15 8 * * 1,3,5")
    assert res is not None
    schedule, time_of_day = res
    assert schedule == {"freq": "weekly", "days": [0, 2, 4]}
    assert time_of_day == "08:15"


def test_cron_to_schedule_sunday_conversion():
    """Cron 0 (or 7) for Sunday converts to DSL 6 (Sunday)."""
    res_0 = cron_to_schedule("0 10 * * 0")
    assert res_0 is not None
    assert res_0[0] == {"freq": "weekly", "days": [6]}
    assert res_0[1] == "10:00"

    res_7 = cron_to_schedule("0 10 * * 7")
    assert res_7 is not None
    assert res_7[0] == {"freq": "weekly", "days": [6]}


def test_cron_to_schedule_monthly():
    """'0 6 15 * *' converts to monthly on day 15 at 06:00."""
    res = cron_to_schedule("0 6 15 * *")
    assert res is not None
    schedule, time_of_day = res
    assert schedule == {"freq": "monthly", "day_of_month": 15}
    assert time_of_day == "06:00"


def test_cron_to_schedule_unparseable():
    """Complex or invalid expressions return None."""
    assert cron_to_schedule("*/15 * * * *") is None
    assert cron_to_schedule("0 9 * 1-6 *") is None
    assert cron_to_schedule("not a cron") is None
    assert cron_to_schedule("") is None


def test_migrate_cron_tasks_end_to_end(tmp_path):
    """Verifies that scheduled_tasks with cron_expression migrate to commitments and stamp migrated_commitment_id."""
    db_file = str(tmp_path / "cron_mig_test.db")
    
    # Initialize DB schema
    mm = MemoryManager(db_path=db_file)

    # Insert test scheduled tasks
    with sqlite3.connect(db_file) as conn:
        conn.execute('''
            INSERT INTO scheduled_tasks (user_id, title, description, schedule_time, cron_expression)
            VALUES (123, 'Morning Workout', 'Hit the gym', '2026-08-25 07:00:00', '0 7 * * 1,3,5')
        ''')
        conn.execute('''
            INSERT INTO scheduled_tasks (user_id, title, description, schedule_time, cron_expression)
            VALUES (123, 'Odd Step Cron', 'Complex cron', '2026-08-25 07:00:00', '*/15 * * * *')
        ''')
        conn.execute('''
            INSERT INTO scheduled_tasks (user_id, title, description, schedule_time, cron_expression)
            VALUES (123, 'One off task', 'No cron', '2026-08-25 07:00:00', '')
        ''')
        conn.commit()

    # Run dry run first
    dry_report = migrate_cron_tasks(user_id=123, dry_run=True, db_path=db_file)
    assert dry_report["migrated"] == 1
    assert dry_report["skipped"] == 1
    assert len(dry_report["unparseable"]) == 1

    # Verify no commitment was written during dry run
    with sqlite3.connect(db_file) as conn:
        cursor = conn.execute("SELECT COUNT(*) FROM commitments WHERE user_id = 123")
        assert cursor.fetchone()[0] == 0

    # Run actual migration
    real_report = migrate_cron_tasks(user_id=123, dry_run=False, db_path=db_file)
    assert real_report["migrated"] == 1
    assert real_report["skipped"] == 1

    # Verify commitment was created and task stamped
    with sqlite3.connect(db_file) as conn:
        conn.row_factory = sqlite3.Row
        c_row = conn.execute("SELECT * FROM commitments WHERE user_id = 123").fetchone()
        assert c_row is not None
        assert c_row["title"] == "Morning Workout"
        assert c_row["schedule_json"] == '{"freq": "weekly", "days": [0, 2, 4]}'
        assert c_row["time_of_day"] == "07:00"

        t_row = conn.execute("SELECT migrated_commitment_id FROM scheduled_tasks WHERE title = 'Morning Workout'").fetchone()
        assert t_row["migrated_commitment_id"] == c_row["id"]

    # Re-running migration is idempotent
    second_report = migrate_cron_tasks(user_id=123, dry_run=False, db_path=db_file)
    assert second_report["migrated"] == 0

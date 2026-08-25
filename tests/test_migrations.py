"""
tests/test_migrations.py — Verify schema creation, safe migrations, and backfills (Phase P1).
"""
import sqlite3
import pytest
from app.memory.memory_manager import MemoryManager


def test_init_db_idempotent(tmp_path):
    """Calling _init_db multiple times on the same database is safe and idempotent."""
    db_file = str(tmp_path / "idempotent_test.db")
    mm1 = MemoryManager(db_path=db_file)
    mm2 = MemoryManager(db_path=db_file)

    with sqlite3.connect(db_file) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]

    assert "commitments" in tables
    assert "commitment_instances" in tables
    assert "accountability_events" in tables
    assert "schema_meta" in tables


def test_commitments_table_columns(temp_db):
    """PRAGMA table_info(commitments) returns all required columns."""
    with sqlite3.connect(temp_db.db_path) as conn:
        cursor = conn.execute("PRAGMA table_info(commitments)")
        cols = {row[1]: row[2] for row in cursor.fetchall()}

    expected_cols = [
        "id", "user_id", "goal_id", "title", "description", "kind", "source",
        "schedule_json", "time_of_day", "grace_minutes", "start_date", "end_date",
        "deadline_date", "is_active", "priority", "current_streak", "longest_streak",
        "last_completed_on", "created_at", "updated_at"
    ]
    for col in expected_cols:
        assert col in cols, f"Column {col} missing from commitments table"


def test_progress_pct_and_activity_backfill(tmp_path):
    """Legacy goals with progress <= 1.0 are backfilled to 0..100 progress_pct."""
    db_file = str(tmp_path / "backfill_test.db")
    
    # Create legacy table without progress_pct
    with sqlite3.connect(db_file) as conn:
        conn.execute('''
            CREATE TABLE user_goals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                progress REAL DEFAULT 0.0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        conn.execute("INSERT INTO user_goals (user_id, title, progress) VALUES (1, 'Goal A', 0.5)")
        conn.execute("INSERT INTO user_goals (user_id, title, progress) VALUES (1, 'Goal B', 75.0)")
        conn.commit()

    # Initialize MemoryManager which runs migrations & backfills
    mm = MemoryManager(db_path=db_file)

    with sqlite3.connect(db_file) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.execute("SELECT title, progress, progress_pct, last_activity_at FROM user_goals ORDER BY id ASC")
        rows = [dict(r) for r in cursor.fetchall()]

    assert rows[0]["progress_pct"] == 50
    assert rows[0]["last_activity_at"] is not None
    assert rows[1]["progress_pct"] == 75


def test_scheduled_tasks_status_backfill(tmp_path):
    """Legacy tasks with is_completed=1 have status backfilled to 'done'."""
    db_file = str(tmp_path / "task_backfill_test.db")

    with sqlite3.connect(db_file) as conn:
        conn.execute('''
            CREATE TABLE scheduled_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                schedule_time TIMESTAMP NOT NULL,
                is_completed INTEGER DEFAULT 0
            )
        ''')
        conn.execute("INSERT INTO scheduled_tasks (user_id, title, schedule_time, is_completed) VALUES (1, 'Task A', '2026-08-25 09:00', 1)")
        conn.execute("INSERT INTO scheduled_tasks (user_id, title, schedule_time, is_completed) VALUES (1, 'Task B', '2026-08-25 09:00', 0)")
        conn.commit()

    mm = MemoryManager(db_path=db_file)

    with sqlite3.connect(db_file) as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.execute("SELECT title, is_completed, status FROM scheduled_tasks ORDER BY id ASC")
        rows = [dict(r) for r in cursor.fetchall()]

    assert rows[0]["status"] == "done"
    assert rows[1]["status"] == "pending"

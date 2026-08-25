"""
backup_db.py — Safely backs up the SQLite database while the app is running.
Uses sqlite3.Connection.backup() to ensure point-in-time consistency.
"""
import os
import sys
import sqlite3
from datetime import datetime, timezone

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.memory.memory_manager import MemoryManager


def backup_database(db_path: str = "app/db/memories.db", backup_dir: str = "app/db/backups") -> str:
    """
    Backs up the SQLite database at `db_path` to `backup_dir/memories_<UTC timestamp>.db`.
    Returns the path to the created backup file.
    """
    # Ensure source database exists / initialized
    if not os.path.exists(db_path):
        # Initialize schema if DB doesn't exist yet
        MemoryManager(db_path=db_path)

    os.makedirs(backup_dir, exist_ok=True)
    utc_timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_filename = f"memories_{utc_timestamp}.db"
    backup_path = os.path.join(backup_dir, backup_filename)

    with sqlite3.connect(db_path) as src_conn:
        with sqlite3.connect(backup_path) as dst_conn:
            src_conn.backup(dst_conn)

    print(f"Database backup created at: {backup_path}")
    return backup_path


if __name__ == "__main__":
    backup_database()

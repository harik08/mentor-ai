"""
tests/test_conftest_fixtures.py — Verify that test fixtures provide isolated environments.
"""
import os
import sqlite3
import pytest


def test_temp_db_is_isolated(temp_db):
    """
    Asserts that temp_db fixture creates an isolated database (not app/db/memories.db)
    and that core schema tables such as chat_sessions exist.
    """
    assert temp_db.db_path != "app/db/memories.db"
    assert os.path.exists(temp_db.db_path)

    with sqlite3.connect(temp_db.db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]

    assert "chat_sessions" in tables
    assert "user_memories" in tables
    assert "user_profiles" in tables


def test_frozen_now_fixture(frozen_now):
    """
    Asserts frozen_now returns the designated test timestamp.
    """
    assert frozen_now.year == 2026
    assert frozen_now.month == 8
    assert frozen_now.day == 25
    assert frozen_now.hour == 9
    assert frozen_now.minute == 0

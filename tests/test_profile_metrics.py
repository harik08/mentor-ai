"""
tests/test_profile_metrics.py — Tests for Focus Profile upgrade & derived metrics (Phase P12).
Verifies life balance derivation, friction points, non-clobbering merge, and data sufficiency flags.
"""
import json
import pytest
from fastapi.testclient import TestClient

from app.accountability import store, tracker, profile_metrics
from app.accountability.models import Commitment
from datetime import datetime, date, timedelta
from app.main import app


def test_empty_data_returns_null_not_defaults(temp_db):
    """With zero tracker data, life balance returns None and data_sufficiency reports insufficient."""
    user_id = 950
    balance = profile_metrics.compute_life_balance(user_id, db_path=temp_db.db_path)
    assert balance is None

    focus = temp_db.get_focus_profile(user_id)
    assert focus["life_balance"] is None
    assert focus["data_sufficiency"]["life_balance"] == "insufficient"


def test_life_balance_from_completion_rates(temp_db):
    """Life balance calculates exact category rates from goals & commitment instances."""
    user_id = 951
    # 1. Goal in Learning category (100% complete)
    temp_db.add_user_goal(user_id, title="Learn Python", category="Learning", progress=100.0)

    # 2. Commitment in Health category (1 done, 1 missed)
    c_id = store.create_commitment(
        user_id=user_id,
        title="Gym Workout",
        kind="habit",
        schedule_json='{"freq":"daily"}',
        db_path=temp_db.db_path
    )
    i1 = store.upsert_instance(commitment_id=c_id, user_id=user_id, due_date=(date.today() - timedelta(days=1)).isoformat(), db_path=temp_db.db_path)
    store.set_instance_status(i1, "done", db_path=temp_db.db_path)
    i2 = store.upsert_instance(commitment_id=c_id, user_id=user_id, due_date=date.today().isoformat(), db_path=temp_db.db_path)
    store.set_instance_status(i2, "missed", db_path=temp_db.db_path)

    balance = profile_metrics.compute_life_balance(user_id, days=30, db_path=temp_db.db_path)
    assert balance is not None
    assert "Learning" in balance
    assert balance["Learning"] == 100
    assert "Health" in balance
    assert balance["Health"] == 50


def test_merge_does_not_clobber(temp_db):
    """Calling update_cognitive_profile with partial or empty values does not overwrite existing good data."""
    user_id = 952
    
    # 1. Initial rich profile
    temp_db.update_cognitive_profile(
        user_id=user_id,
        mindset="Growth-oriented, analytical thinker",
        strategy="Challenge excuses firmly with concrete data",
        capabilities=json.dumps({"strengths": ["Discipline", "Focus"], "emerging_skills": ["Delegation"]})
    )

    # Verify initial write
    prof1 = temp_db.get_cognitive_profile(user_id)
    assert prof1["mindset"] == "Growth-oriented, analytical thinker"
    assert "Discipline" in prof1["capabilities"]

    # 2. LLM returns empty mindset and unclassified strategy
    temp_db.update_cognitive_profile(
        user_id=user_id,
        mindset="",
        strategy="unclassified"
    )

    # Verify existing mindset and strategy were preserved!
    prof2 = temp_db.get_cognitive_profile(user_id)
    assert prof2["mindset"] == "Growth-oriented, analytical thinker"
    assert prof2["coaching_strategy"] == "Challenge excuses firmly with concrete data"
    assert "Discipline" in prof2["capabilities"]


def test_derived_friction_points_win(temp_db):
    """Repeated misses generate real friction points that overlay onto cognitive profile capabilities."""
    user_id = 953
    c_id = store.create_commitment(
        user_id=user_id,
        title="Morning Run",
        kind="habit",
        schedule_json='{"freq":"daily"}',
        db_path=temp_db.db_path
    )
    # Add 3 misses in last 14 days
    today = date.today()
    for d_offset in [1, 2, 3]:
        dt = (today - timedelta(days=d_offset)).isoformat()
        inst_id = store.upsert_instance(commitment_id=c_id, user_id=user_id, due_date=dt, db_path=temp_db.db_path)
        store.set_instance_status(inst_id, "missed", db_path=temp_db.db_path)

    friction = profile_metrics.compute_friction_points(user_id, db_path=temp_db.db_path)
    assert len(friction) >= 1
    assert "Morning Run" in friction[0]
    assert "3 misses" in friction[0]

    # Updating profile merges derived friction into capabilities
    temp_db.update_cognitive_profile(user_id=user_id, mindset="Determined")
    focus = temp_db.get_focus_profile(user_id)
    assert any("Morning Run" in fp for fp in focus["capabilities"]["friction_points"])


def test_get_focus_profile_api(temp_db, monkeypatch):
    """GET /api/profile/focus returns status ok with focus profile and sufficiency flags."""
    monkeypatch.setattr("app.main.memory_manager", temp_db)
    client = TestClient(app)
    
    res = client.get("/api/profile/focus?user_id=954")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert "profile" in data
    assert "data_sufficiency" in data["profile"]

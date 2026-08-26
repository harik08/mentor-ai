"""
tests/test_tracker_router.py — Tests for Tracker API endpoints (Phase P4).
Uses FastAPI TestClient to test all /api/tracker routes against an isolated test database.
"""
import pytest
from fastapi.testclient import TestClient
import app.main as app_main
from app.accountability import store, tracker


@pytest.fixture
def client(temp_db, monkeypatch):
    """Sets up TestClient with temp_db patched."""
    monkeypatch.setattr(app_main, "memory_manager", temp_db)
    monkeypatch.setattr(store, "DB_PATH", temp_db.db_path)
    return TestClient(app_main.app)


def test_commitment_crud_endpoints(client, temp_db):
    """Test POST, GET, PUT, and DELETE for /api/tracker/commitments."""
    # 1. POST /api/tracker/commitments
    create_res = client.post("/api/tracker/commitments", json={
        "user_id": 301,
        "title": "Gym Daily",
        "description": "Leg day and cardio",
        "kind": "habit",
        "schedule_json": '{"freq":"daily"}',
        "time_of_day": "07:00",
        "priority": 1
    })
    assert create_res.status_code == 200
    assert create_res.json()["status"] == "ok"
    c_id = create_res.json()["id"]
    assert c_id > 0

    # 2. GET /api/tracker/commitments
    list_res = client.get("/api/tracker/commitments", params={"user_id": 301})
    assert list_res.status_code == 200
    comms = list_res.json()["commitments"]
    assert len(comms) == 1
    assert comms[0]["id"] == c_id
    assert comms[0]["title"] == "Gym Daily"

    # 3. PUT /api/tracker/commitments/{id}
    update_res = client.put(f"/api/tracker/commitments/{c_id}", json={"title": "Gym Heavy"})
    assert update_res.status_code == 200
    assert update_res.json() == {"status": "ok"}

    # 4. DELETE /api/tracker/commitments/{id} (soft-deactivates)
    del_res = client.delete(f"/api/tracker/commitments/{c_id}")
    assert del_res.status_code == 200
    assert del_res.json()["deactivated_id"] == c_id

    # Active list is now empty
    active_res = client.get("/api/tracker/commitments", params={"user_id": 301, "include_inactive": False})
    assert len(active_res.json()["commitments"]) == 0

    # Inactive list shows the commitment
    all_res = client.get("/api/tracker/commitments", params={"user_id": 301, "include_inactive": True})
    assert len(all_res.json()["commitments"]) == 1
    assert all_res.json()["commitments"][0]["is_active"] == 0


def test_day_and_week_endpoints(client, temp_db):
    """Test GET /api/tracker/day and GET /api/tracker/week."""
    c_id = store.create_commitment(302, "Hydrate 3L", schedule_json='{"freq":"daily"}', start_date="2026-08-20", db_path=temp_db.db_path)

    # GET /api/tracker/day
    day_res = client.get("/api/tracker/day", params={"user_id": 302, "date": "2026-08-25"})
    assert day_res.status_code == 200
    data = day_res.json()
    assert data["date"] == "2026-08-25"
    assert len(data["items"]) == 1
    assert data["counts"]["total"] == 1
    assert data["counts"]["pending"] == 1

    # GET /api/tracker/week
    week_res = client.get("/api/tracker/week", params={"user_id": 302, "start": "2026-08-20"})
    assert week_res.status_code == 200
    week_data = week_res.json()
    assert len(week_data["week"]) == 7


def test_status_update_done(client, temp_db):
    """POST /api/tracker/instances/{id}/status with status='done' updates row and bumps streak."""
    c_id = store.create_commitment(303, "Daily Walk", schedule_json='{"freq":"daily"}', db_path=temp_db.db_path)
    inst_id = store.upsert_instance(c_id, 303, "2026-08-25", db_path=temp_db.db_path)

    res = client.post(f"/api/tracker/instances/{inst_id}/status", json={"status": "done", "note": "Walked 5km"})
    assert res.status_code == 200
    assert res.json()["status"] == "done"
    assert res.json()["note"] == "Walked 5km"

    comm = store.get_commitment(c_id, db_path=temp_db.db_path)
    assert comm["current_streak"] == 1


def test_skip_intent_and_skip_friction_409(client, temp_db):
    """POST status='skipped' without confirmed returns 409 + friction payload; with confirmed + reason returns 200."""
    c_id = store.create_commitment(304, "Meditate", schedule_json='{"freq":"daily"}', db_path=temp_db.db_path)
    store.update_commitment(c_id, current_streak=7, db_path=temp_db.db_path)
    inst_id = store.upsert_instance(c_id, 304, "2026-08-25", db_path=temp_db.db_path)

    # 1. Direct call to skip-intent endpoint
    intent_res = client.post(f"/api/tracker/instances/{inst_id}/skip-intent")
    assert intent_res.status_code == 200
    assert intent_res.json()["current_streak"] == 7
    assert "7-day streak" in intent_res.json()["prompt"]

    # 2. Status update skipped WITHOUT confirmed -> 409 with friction payload
    skip_unconfirmed = client.post(f"/api/tracker/instances/{inst_id}/status", json={"status": "skipped"})
    assert skip_unconfirmed.status_code == 409
    assert "current_streak" in skip_unconfirmed.json()
    assert skip_unconfirmed.json()["current_streak"] == 7

    # 3. Status update skipped WITH confirmed + valid skip_reason -> 200
    skip_confirmed = client.post(f"/api/tracker/instances/{inst_id}/status", json={
        "status": "skipped",
        "confirmed": True,
        "skip_reason": "rest_day",
        "note": "Rest day"
    })
    assert skip_confirmed.status_code == 200
    assert skip_confirmed.json()["status"] == "skipped"

    # Streak stays frozen at 7
    comm = store.get_commitment(c_id, db_path=temp_db.db_path)
    assert comm["current_streak"] == 7


def test_status_update_validation_errors(client, temp_db):
    """Invalid status values return HTTP 422 or 400."""
    c_id = store.create_commitment(305, "Journal", db_path=temp_db.db_path)
    inst_id = store.upsert_instance(c_id, 305, "2026-08-25", db_path=temp_db.db_path)

    res = client.post(f"/api/tracker/instances/{inst_id}/status", json={"status": "non_existent_status"})
    assert res.status_code == 422


def test_get_state_endpoint(client, temp_db):
    """GET /api/tracker/state returns structured state dictionary."""
    res = client.get("/api/tracker/state", params={"user_id": 306})
    assert res.status_code == 200
    data = res.json()
    assert "date" in data
    assert "due_today" in data
    assert "completed_today" in data
    assert "compliance_7d" in data

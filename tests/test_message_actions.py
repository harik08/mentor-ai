"""
tests/test_message_actions.py — Tests for message action persistence (Phase P11 / D10 fix).
Verifies stable primary key ID addressing, null column handling, index fallback window matching,
and API endpoint responses.
"""
import json
import pytest
from fastapi.testclient import TestClient


def test_update_by_id_persists(temp_db):
    """Writing a message status by message_id persists and is visible in get_session_history and get_message_by_id."""
    session_hash = "sess_p11_test_1"
    msg_id = temp_db.add_chat_message(
        session_hash=session_hash,
        role="ai",
        content="Let's add a workout goal.",
        task_proposal=json.dumps({"title": "Daily Gym", "schedule_time": "07:00"}),
        task_status="pending"
    )
    assert msg_id is not None
    assert isinstance(msg_id, int)

    success = temp_db.update_message_status(msg_id, task_status="scheduled")
    assert success is True

    # Read back through get_session_history
    history = temp_db.get_session_history(session_hash)
    assert len(history) == 1
    assert history[0]["id"] == msg_id
    assert history[0]["task_status"] == "scheduled"

    # Read back through get_message_by_id
    msg = temp_db.get_message_by_id(msg_id)
    assert msg is not None
    assert msg["id"] == msg_id
    assert msg["task_status"] == "scheduled"


def test_update_unknown_id_returns_false(temp_db):
    """Updating a non-existent message ID returns False and does not raise."""
    result = temp_db.update_message_status(999999, task_status="scheduled")
    assert result is False


def test_action_bridge_status_persists_when_column_was_null(temp_db):
    """Updating action_bridge status when the column was originally NULL creates a minimal status dict."""
    session_hash = "sess_p11_test_null_bridge"
    msg_id = temp_db.add_chat_message(
        session_hash=session_hash,
        role="ai",
        content="AI suggestion without initial action bridge."
    )
    assert msg_id is not None

    success = temp_db.update_message_status(msg_id, action_bridge_status="added")
    assert success is True

    msg = temp_db.get_message_by_id(msg_id)
    assert msg is not None
    assert msg["action_bridge"] == {"status": "added"}


def test_action_bridge_status_updates_existing_bridge(temp_db):
    """Updating action_bridge status on a message with existing bridge preserves other fields."""
    session_hash = "sess_p11_test_existing_bridge"
    initial_bridge = {"core_desire": "Get Fit", "suggested_goal_title": "Gym 3x/week", "status": "pending"}
    msg_id = temp_db.add_chat_message(
        session_hash=session_hash,
        role="ai",
        content="Here is a goal suggestion",
        action_bridge=json.dumps(initial_bridge)
    )

    success = temp_db.update_message_status(msg_id, action_bridge_status="added")
    assert success is True

    msg = temp_db.get_message_by_id(msg_id)
    assert msg["action_bridge"]["status"] == "added"
    assert msg["action_bridge"]["core_desire"] == "Get Fit"
    assert msg["action_bridge"]["suggested_goal_title"] == "Gym 3x/week"


def test_index_fallback_matches_session_window(temp_db):
    """Fallback index resolution operates on the same 100-message window that get_session_history serves."""
    session_hash = "sess_p11_window_test"
    
    # Seed 150 messages
    msg_ids = []
    for i in range(150):
        m_id = temp_db.add_chat_message(
            session_hash=session_hash,
            role="user" if i % 2 == 0 else "ai",
            content=f"Message {i}"
        )
        msg_ids.append(m_id)

    # get_session_history with limit=100 returns the last 100 messages (chronological order)
    # The first element in history (index 0) is message 50 (i.e. msg_ids[50])
    history = temp_db.get_session_history(session_hash, limit=100)
    assert len(history) == 100
    target_msg_id = history[5]["id"]
    assert target_msg_id == msg_ids[55]

    # Updating via message_index=5 should update msg_ids[55]
    success = temp_db.update_message_status_by_index(session_hash, message_index=5, task_status="scheduled")
    assert success is True

    updated_msg = temp_db.get_message_by_id(target_msg_id)
    assert updated_msg["task_status"] == "scheduled"


def test_api_message_status_endpoints(temp_db, monkeypatch):
    """Test FastAPI PUT /api/messages/status and GET /api/messages/{id}."""
    import app.main as app_main

    # Patch memory_manager in app.main to use temp_db
    monkeypatch.setattr(app_main, "memory_manager", temp_db)

    client = TestClient(app_main.app)

    # Create message
    msg_id = temp_db.add_chat_message("sess_api_test", "ai", "Test proposal", task_status="pending")

    # GET /api/messages/{id}
    res = client.get(f"/api/messages/{msg_id}")
    assert res.status_code == 200
    assert res.json()["id"] == msg_id
    assert res.json()["task_status"] == "pending"

    # PUT /api/messages/status with message_id
    res = client.put("/api/messages/status", json={"message_id": msg_id, "task_status": "scheduled"})
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}

    # Verify updated
    res = client.get(f"/api/messages/{msg_id}")
    assert res.json()["task_status"] == "scheduled"

    # PUT /api/messages/status with invalid ID -> 404
    res = client.put("/api/messages/status", json={"message_id": 999999, "task_status": "scheduled"})
    assert res.status_code == 404

    # GET /api/messages/999999 -> 404
    res = client.get("/api/messages/999999")
    assert res.status_code == 404

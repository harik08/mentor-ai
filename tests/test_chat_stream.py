"""
tests/test_chat_stream.py — Integration tests for /api/chat/stream endpoint.
Verifies thought emission, token streaming, [STREAM_END] sentinel, resilience to persistence errors,
and proper parsing of [CONFIRM_DONE] tags without leaking into saved history.
"""
import json
import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from fastapi.testclient import TestClient
from app.main import app


@pytest.fixture
def client(temp_db):
    mock_vm = MagicMock()
    mock_vm.retrieve_relevant_context.return_value = ""
    mock_vm.add_interaction.return_value = None
    with patch("app.main.memory_manager", temp_db), \
         patch("app.main.vector_memory", mock_vm), \
         patch("app.scheduler.summarization_scheduler.check_and_summarize_active_session", new=AsyncMock()):
        yield TestClient(app)



async def fake_stream_generator(*args, **kwargs):
    yield "Hello "
    yield "there! "
    yield "How can I help you grow today?"


async def fake_confirm_done_stream(*args, **kwargs):
    yield "Great job finishing your workout! [CONFIRM_DONE]{\"item_id\": 101, \"title\": \"Workout\"}[/CONFIRM_DONE] Keep going!"


def test_stream_emits_thought_content_and_end_sentinel(client):
    """Test that streaming emits thought, content, chunks, and terminal [STREAM_END]."""
    with patch("app.main.llm_router.get_response_stream", side_effect=fake_stream_generator), \
         patch("app.services.cognitive_analyzer.CognitiveAnalyzer.analyze_state", new=AsyncMock(return_value={"internal_thought": "Context ok"})):
        
        response = client.post("/api/chat/stream", json={
            "message": "Hello mentor",
            "session_hash": "session_test_stream_01",
            "user_id": 12345,
            "is_temporary": False
        })
        
        assert response.status_code == 200
        content = response.text
        assert "[THOUGHT] Analyzing context..." in content
        assert "[CONTENT] " in content
        assert "Hello there! How can I help you grow today?" in content
        assert "[STREAM_END]" in content


def test_stream_survives_persistence_failure(client, temp_db):
    """If saving AI reply to DB throws an exception, stream still completes with [STREAM_END] to the client."""
    original_add = temp_db.add_chat_message

    def conditional_add(session_hash, role, content, **kwargs):
        if role == "ai":
            raise RuntimeError("DB Lock on AI save")
        return original_add(session_hash, role, content, **kwargs)

    with patch("app.main.llm_router.get_response_stream", side_effect=fake_stream_generator), \
         patch("app.services.cognitive_analyzer.CognitiveAnalyzer.analyze_state", new=AsyncMock(return_value={"internal_thought": "ok"})), \
         patch.object(temp_db, "add_chat_message", side_effect=conditional_add):
        
        response = client.post("/api/chat/stream", json={
            "message": "Hello mentor",
            "session_hash": "session_test_stream_02",
            "user_id": 12345,
            "is_temporary": False
        })
        
        assert response.status_code == 200
        content = response.text
        assert "Hello there!" in content
        assert "[STREAM_END]" in content


def test_confirm_done_is_stripped_from_saved_reply(client, temp_db):
    """[CONFIRM_DONE] tags are parsed into action_bridge and stripped from clean_reply in the DB."""
    with patch("app.main.llm_router.get_response_stream", side_effect=fake_confirm_done_stream), \
         patch("app.services.cognitive_analyzer.CognitiveAnalyzer.analyze_state", new=AsyncMock(return_value={"internal_thought": "ok"})):
        
        response = client.post("/api/chat/stream", json={
            "message": "I finished my workout",
            "session_hash": "session_test_stream_03",
            "user_id": 12345,
            "is_temporary": False
        })
        
        assert response.status_code == 200
        assert "[STREAM_END]" in response.text
        
        # Check DB saved message
        msgs = temp_db.select_history("session_test_stream_03")
        ai_msgs = [m for m in msgs if m["role"] == "ai"]
        assert len(ai_msgs) == 1
        clean_content = ai_msgs[0]["content"]
        assert "[CONFIRM_DONE]" not in clean_content
        assert "[/CONFIRM_DONE]" not in clean_content
        assert "Great job finishing your workout! Keep going!" == clean_content


def test_temporary_session_is_not_persisted(client, temp_db):
    """Temporary sessions stream normally but do not write messages to the database."""
    with patch("app.main.llm_router.get_response_stream", side_effect=fake_stream_generator), \
         patch("app.services.cognitive_analyzer.CognitiveAnalyzer.analyze_state", new=AsyncMock(return_value={})):
        
        response = client.post("/api/chat/stream", json={
            "message": "Secret temporary note",
            "session_hash": "temporary",
            "user_id": 12345,
            "is_temporary": True
        })
        
        assert response.status_code == 200
        assert "[STREAM_END]" in response.text
        
        msgs = temp_db.select_history("temporary")
        assert len(msgs) == 0


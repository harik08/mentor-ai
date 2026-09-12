"""
tests/test_long_message_and_dedupe_fixes.py — Regression tests for:
1. Active streams release (_active_streams leak fix).
2. Scheduler multi-tick deduplication (no repeated mentoring advice).
3. Consecutive user turn deduplication in GeminiService and chat_stream.
4. Cognitive analyzer long input truncation and timeout resilience.
5. Unified daily push quota counting across both tables.
"""
import pytest
import asyncio
from unittest.mock import patch, MagicMock, AsyncMock
from fastapi.testclient import TestClient

from app.main import app, _active_streams
from app.accountability import store, events
from app.accountability.models import AccountabilityState
from app.scheduler import accountability_scheduler
from app.services.task_service import TaskService
from app.services.cognitive_analyzer import CognitiveAnalyzer
from app.services.gemini_service import GeminiService
from app.config.settings import settings


@pytest.fixture
def client(temp_db):
    mock_vm = MagicMock()
    mock_vm.retrieve_relevant_context.return_value = ""
    mock_vm.add_interaction.return_value = None
    with patch("app.main.memory_manager", temp_db), \
         patch("app.main.vector_memory", mock_vm), \
         patch("app.scheduler.summarization_scheduler.check_and_summarize_active_session", new=AsyncMock()):
        yield TestClient(app)


async def sample_stream_gen(*args, **kwargs):
    yield "Hello "
    yield "world!"


def test_active_streams_released_after_stream_completes(client):
    """Verify that _active_streams is cleanly discarded after a stream finishes, allowing subsequent messages."""
    session_hash = "sess_active_stream_test_01"
    
    with patch("app.main.llm_router.get_response_stream", side_effect=sample_stream_gen), \
         patch("app.services.cognitive_analyzer.CognitiveAnalyzer.analyze_state", new=AsyncMock(return_value={"internal_thought": "Ready"})):
        
        # Turn 1
        res1 = client.post("/api/chat/stream", json={
            "message": "Message 1",
            "session_hash": session_hash,
            "user_id": 12345
        })
        assert res1.status_code == 200
        assert session_hash not in _active_streams

        # Turn 2 in same session must succeed, NOT 429
        res2 = client.post("/api/chat/stream", json={
            "message": "Message 2",
            "session_hash": session_hash,
            "user_id": 12345
        })
        assert res2.status_code == 200
        assert session_hash not in _active_streams


def test_active_streams_released_on_stream_failure(client):
    """Verify that if an exception occurs during stream preparation, _active_streams is cleanly discarded."""
    session_hash = "sess_active_stream_err_01"

    async def err_analyzer(*args, **kwargs):
        raise RuntimeError("Forced prep error")

    with patch("app.main.format_memories_for_prompt", side_effect=RuntimeError("Prep failed")):
        res = client.post("/api/chat/stream", json={
            "message": "Failing message",
            "session_hash": session_hash,
            "user_id": 12345
        })
        assert res.status_code == 500
        assert session_hash not in _active_streams


@pytest.mark.asyncio
async def test_scheduler_multi_tick_does_not_duplicate_advice(temp_db, monkeypatch):
    """
    On Tick 1, pending events are dispatched and marked handled.
    On Tick 2 (5 mins later), the exact same state/detected events must NOT fire again or call LLM.
    """
    monkeypatch.setattr(accountability_scheduler, "is_quiet_hours", lambda now=None: False)
    monkeypatch.setattr(settings, "ACC_MAX_PROACTIVE_PER_DAY", 10)
    
    mock_push = AsyncMock()
    mock_llm = AsyncMock(return_value="Action item: complete workout.")
    monkeypatch.setattr(accountability_scheduler, "send_push_notification", mock_push)
    monkeypatch.setattr(accountability_scheduler.llm_router, "get_response", mock_llm)

    user_id = 1111
    ev_list = [
        {
            "event_type": "repeated_miss",
            "severity": 1,
            "subject_type": "commitment",
            "subject_id": 42,
            "payload": {"title": "Gym", "miss_count": 3},
            "dedupe_key": "rep_miss:42:2026-09-13"
        }
    ]
    state = AccountabilityState(date="2026-09-13", repeated_failures=[{"title": "Gym", "miss_count": 3}])
    task_svc = TaskService(db_path=temp_db.db_path)

    # Tick 1:
    events.persist_events(user_id, ev_list, db_path=temp_db.db_path)
    await accountability_scheduler.dispatch_events(
        user_id=user_id,
        detected_events=ev_list,
        state=state,
        memory_manager=temp_db,
        task_service=task_svc,
        db_path=temp_db.db_path
    )
    assert mock_push.call_count == 1
    assert mock_llm.call_count == 1

    # Tick 2 (5 minutes later): state detects same event again
    events.persist_events(user_id, ev_list, db_path=temp_db.db_path)
    await accountability_scheduler.dispatch_events(
        user_id=user_id,
        detected_events=ev_list,
        state=state,
        memory_manager=temp_db,
        task_service=task_svc,
        db_path=temp_db.db_path
    )

    # Push count and LLM count MUST NOT increase on Tick 2!
    assert mock_push.call_count == 1
    assert mock_llm.call_count == 1


@pytest.mark.asyncio
async def test_gemini_service_deduplicates_trailing_user_message(monkeypatch):
    """Verify GeminiService does not send consecutive identical user messages."""
    service = GeminiService()
    captured_messages = []

    async def mock_acompletion(*args, **kwargs):
        captured_messages.extend(kwargs.get("messages", []))
        mock_resp = MagicMock()
        mock_resp.choices = [MagicMock(message=MagicMock(content="Response"))]
        return mock_resp

    with patch("litellm.acompletion", side_effect=mock_acompletion):
        history = [
            {"role": "user", "content": "My long prompt text"},
        ]
        await service.generate_response(
            user_message="My long prompt text",
            system_prompt="System instructions",
            chat_history=history,
            override_models=["gemini/gemini-2.0-flash"]
        )

    # Assert only ONE user turn is present with "My long prompt text"
    user_turns = [m for m in captured_messages if m.get("role") == "user"]
    assert len(user_turns) == 1
    assert user_turns[0]["content"] == "My long prompt text"


@pytest.mark.asyncio
async def test_cognitive_analyzer_truncates_long_input(monkeypatch):
    """Verify CognitiveAnalyzer truncates large user inputs before sending to the model."""
    very_long_input = "I am feeling overwhelmed with tasks. " * 200  # ~7,000 characters
    captured_user_msg = []

    async def mock_router_get_response(user_message, **kwargs):
        captured_user_msg.append(user_message)
        return '{"internal_thought": "User overwhelmed", "recommended_mode": "reflective_exploration", "emotional_intensity": "medium", "conversational_trajectory": "opening", "recommended_protocol": "standard", "mode_confidence": 0.9, "follow_up_focus": "", "extracted_task": null, "extracted_directive": null, "suggested_action_bridge": null}'

    with patch("app.services.router.llm_router.get_response", side_effect=mock_router_get_response):
        res = await CognitiveAnalyzer.analyze_state(very_long_input, chat_history=[])
        assert res["recommended_mode"] == "reflective_exploration"
        assert len(captured_user_msg) == 1
        # Truncated input in the prompt should be <= 1000 chars of user_text
        assert "Latest User Message:" in captured_user_msg[0]
        # The 7,000 char repetition should NOT be present in full
        assert len(captured_user_msg[0]) < 2500


def test_unified_daily_push_limit(temp_db):
    """Verify store.count_dispatched_today unifies accountability_events and proactive_interventions."""
    user_id = 8888
    import sqlite3
    from app.utils.tz import today_ist
    today_str = today_ist().isoformat()

    # 0 initially
    assert store.count_dispatched_today(user_id, db_path=temp_db.db_path) == 0

    # 1 accountability event handled
    with sqlite3.connect(temp_db.db_path) as conn:
        conn.execute(
            "INSERT INTO accountability_events (user_id, event_type, severity, dedupe_key, status, handled_at) VALUES (?, ?, ?, ?, 'handled', CURRENT_TIMESTAMP)",
            (user_id, "no_checkin", 1, f"dedupe:1:{today_str}")
        )
        conn.commit()
    assert store.count_dispatched_today(user_id, db_path=temp_db.db_path) == 1

    # 1 proactive intervention logged
    temp_db.log_proactive_intervention(user_id, "daily_briefing", "Good morning!")
    assert store.count_dispatched_today(user_id, db_path=temp_db.db_path) == 2


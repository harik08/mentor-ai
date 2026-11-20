"""Undo is scoped to a turn and wins races with late SQL/vector writes."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

import app.main as main
from app.memory.vector_store import VectorMemoryManager


def test_undo_preserves_old_and_proactive_messages_and_blocks_late_writes(temp_db):
    temp_db.add_chat_message("chat", "user", "Older message")
    assert temp_db.start_chat_turn("chat", "turn-1")
    temp_db.add_chat_message("chat", "user", "Undo me", turn_id="turn-1")
    temp_db.add_chat_message("chat", "ai", "Partial answer", turn_id="turn-1")
    temp_db.add_chat_message("chat", "ai", "Independent nudge", message_kind="proactive")
    # The summary cursor cannot skip over the still-active turn.
    assert temp_db.get_unsummarized_messages("chat")[-1]["content"] == "Older message"
    temp_db.undo_chat_turn("chat", "turn-1")
    temp_db.undo_chat_turn("chat", "turn-1")
    assert [m["content"] for m in temp_db.get_session_history("chat")] == ["Older message", "Independent nudge"]
    with pytest.raises(ValueError):
        temp_db.add_chat_message("chat", "ai", "Late answer", turn_id="turn-1")
    assert not temp_db.finish_chat_turn("chat", "turn-1")
    assert not temp_db.start_chat_turn("chat", "turn-1")
    assert temp_db.start_chat_turn("chat", "turn-2")
    temp_db.add_chat_message("chat", "user", "Next message", turn_id="turn-2")
    temp_db.undo_chat_turn("chat", "turn-1")
    assert temp_db.get_session_history("chat")[-1]["content"] == "Next message"


async def test_stop_before_send_is_persisted_and_wrong_session_cannot_undo(temp_db, monkeypatch):
    monkeypatch.setattr(main, "memory_manager", temp_db)
    vector = MagicMock()
    monkeypatch.setattr(main, "vector_memory", vector)
    result = await main.undo_turn("chat", main.UndoTurnRequest(turn_id="early"))
    assert result["status"] == "undone"
    assert not temp_db.start_chat_turn("chat", "early")
    with pytest.raises(HTTPException) as error:
        await main.undo_turn("other-chat", main.UndoTurnRequest(turn_id="early"))
    assert error.value.status_code == 409
    vector.delete_turn_interactions.assert_called_once_with("early")


@pytest.mark.parametrize("research", [False, True])
async def test_live_stop_cancels_only_its_producer(temp_db, monkeypatch, research):
    monkeypatch.setattr(main, "memory_manager", temp_db)
    monkeypatch.setattr(main, "vector_memory", MagicMock())
    monkeypatch.setattr(main.CognitiveAnalyzer, "analyze_state", AsyncMock(return_value={}))
    ready = asyncio.Event()
    chunks = []

    async def fake_stream(*args, **kwargs):
        yield "Partial reply"
        await asyncio.Event().wait()

    if research:
        monkeypatch.setattr("app.services.research_service.execute_research_stream", fake_stream)
        endpoint = main.execute_deep_research
        req = main.ResearchExecuteRequest(session_hash="chat", turn_id="live", query="Research this", plan={})
    else:
        monkeypatch.setattr(main.llm_router, "get_response_stream", fake_stream)
        endpoint = main.chat_stream
        req = main.ChatStreamRequest(session_hash="chat", turn_id="live", message="Explain this")

    async def produce():
        response = await endpoint(req)
        async for chunk in response.body_iterator:
            chunks.append(chunk)
            if chunk == "Partial reply":
                ready.set()

    producer = asyncio.create_task(produce())
    other = asyncio.create_task(asyncio.Event().wait())
    main._active_streams["other"] = ("other-turn", other)
    try:
        await asyncio.wait_for(ready.wait(), 2)
        await main.undo_turn("chat", main.UndoTurnRequest(turn_id="live"))
        with pytest.raises(asyncio.CancelledError):
            await producer
        assert not other.done()
        assert main._active_streams["other"][0] == "other-turn"
        assert "chat" not in main._active_streams
        assert temp_db.get_session_history("chat") == []
        assert temp_db.get_chat_turn_status("chat", "live") == "undone"
    finally:
        producer.cancel()
        other.cancel()
        await asyncio.gather(producer, other, return_exceptions=True)
        main._active_streams.clear()


def test_undo_waits_for_vector_write_and_late_indexing_is_suppressed(temp_db, tmp_path):
    started, release = Event(), Event()
    docs = []
    store = MagicMock()

    def add_texts(**kwargs):
        started.set()
        assert release.wait(2)
        docs.extend(kwargs["metadatas"])

    store.add_texts.side_effect = add_texts
    store.delete.side_effect = lambda **kwargs: docs.clear()
    vm = VectorMemoryManager(str(tmp_path / "vectors"))
    vm._initialized = True
    vm._vector_store = store
    temp_db.start_chat_turn("chat", "vector-turn")
    with ThreadPoolExecutor(max_workers=2) as executor:
        write = executor.submit(vm.add_interaction, 1, "Question", "Reply", "chat", "vector-turn", temp_db.db_path)
        assert started.wait(2)
        temp_db.undo_chat_turn("chat", "vector-turn")
        delete = executor.submit(vm.delete_turn_interactions, "vector-turn")
        release.set()
        write.result(timeout=2)
        delete.result(timeout=2)
    assert docs == []
    vm.add_interaction(1, "Question", "Late reply", "chat", "vector-turn", temp_db.db_path)
    store.add_texts.assert_called_once()


def test_planned_turn_resumes_without_duplicate_user_message(temp_db):
    assert temp_db.start_chat_turn("chat", "plan")
    temp_db.add_chat_message("chat", "user", "Research this", turn_id="plan")
    assert temp_db.finish_chat_turn("chat", "plan", planned=True)
    assert temp_db.get_unsummarized_messages("chat") == []
    assert temp_db.start_chat_turn("chat", "plan", resume=True)
    temp_db.add_chat_message("chat", "ai", "Research result", turn_id="plan")
    assert temp_db.finish_chat_turn("chat", "plan")
    assert len(temp_db.get_unsummarized_messages("chat")) == 2

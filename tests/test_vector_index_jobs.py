import sqlite3
from unittest.mock import MagicMock

import pytest
from app.memory.memory_manager import MemoryManager
from app.memory.vector_store import VectorMemoryManager
from app.scheduler.vector_index_scheduler import process_pending_vector_jobs


def complete(mm, turn='turn'):
    mm.set_current_session(12345, 'chat')
    mm.start_chat_turn('chat', turn)
    mm.add_chat_message('chat', 'user', 'Question', turn_id=turn)
    assert mm.complete_chat_turn('chat', turn, 12345, 'Reply')


@pytest.mark.asyncio
async def test_pending_index_recovers_after_failure_and_restart(temp_db):
    complete(temp_db)
    vector = MagicMock()
    vector.add_interaction.side_effect = [RuntimeError('Index unavailable'), True]
    await process_pending_vector_jobs(temp_db, vector)
    assert temp_db.get_pending_vector_jobs() == []  # Backoff, not forgotten work.
    with sqlite3.connect(temp_db.db_path) as conn:
        assert conn.execute('SELECT attempts FROM vector_index_jobs').fetchone() == (1,)
        conn.execute('UPDATE vector_index_jobs SET next_attempt_at = 0')
    restarted = MemoryManager(temp_db.db_path)
    assert len(restarted.get_pending_vector_jobs()) == 1
    await process_pending_vector_jobs(restarted, vector)
    assert restarted.get_pending_vector_jobs() == []
    assert len(restarted.get_session_history('chat')) == 2


def test_reply_completion_and_index_job_are_atomic_and_undo_cancels_work(temp_db):
    temp_db.start_chat_turn('chat', 'blocked')
    temp_db.add_chat_message('chat', 'user', 'Question', turn_id='blocked')
    with sqlite3.connect(temp_db.db_path) as conn:
        conn.execute("CREATE TRIGGER no_jobs BEFORE INSERT ON vector_index_jobs BEGIN SELECT RAISE(FAIL, 'Unavailable'); END")
    with pytest.raises(sqlite3.IntegrityError):
        temp_db.complete_chat_turn('chat', 'blocked', 12345, 'Must roll back')
    assert temp_db.get_chat_turn_status('chat', 'blocked') == 'active'
    assert len(temp_db.get_session_history('chat')) == 1
    with sqlite3.connect(temp_db.db_path) as conn:
        conn.execute('DROP TRIGGER no_jobs')
    assert temp_db.complete_chat_turn('chat', 'blocked', 12345, 'Reply')
    assert not temp_db.complete_chat_turn('chat', 'blocked', 12345, 'Duplicate')
    temp_db.undo_chat_turn('chat', 'blocked')
    assert temp_db.get_pending_vector_jobs() == []
    assert not temp_db.complete_chat_turn('chat', 'blocked', 12345, 'Late')


def test_vector_replay_uses_same_document_id(temp_db, tmp_path):
    complete(temp_db)
    vm = VectorMemoryManager(str(tmp_path / 'vectors'))
    vm._initialized = True
    vm._vector_store = MagicMock()
    for _ in range(2):
        assert vm.add_interaction(12345, 'Question', 'Reply', 'chat', 'turn', temp_db.db_path)
    assert all(call.kwargs['ids'] == ['turn:turn:user:0', 'turn:turn:assistant:0'] for call in vm._vector_store.add_texts.call_args_list)

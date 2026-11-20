import json
from datetime import datetime
from pathlib import Path
import sqlite3
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from app.memory.vector_store import VectorMemoryManager
from app.scheduler import summarization_scheduler as scheduler
from app.scheduler import routine_scheduler
from app.services.task_service import TaskService
from scripts.backup_db import backup_bundle, restore_bundle


async def test_derived_memory_failure_retries_after_summary_without_resummarizing(temp_db):
    temp_db.set_current_session(12345,'chat')
    for role in ('user','ai'):
        temp_db.add_chat_message('chat',role,'A meaningful saved conversation')
    messages = temp_db.get_unsummarized_messages('chat')
    assert temp_db.save_conversation_summary(12345,'chat','A summary',2,messages[0]['created_at'],messages[-1]['created_at'],source_messages=messages)
    with patch.object(scheduler,'extract_and_update_memories',new=AsyncMock(side_effect=[False,True])) as extraction, patch('app.services.reflection_agent.analyze_mentee_progress',new=AsyncMock(return_value=True)) as reflection:
        await scheduler.process_derived_jobs(temp_db)
        with sqlite3.connect(temp_db.db_path) as conn:
            assert conn.execute('SELECT memory_done,reflection_done FROM derived_memory_jobs').fetchone() == (0,1)
            conn.execute('UPDATE derived_memory_jobs SET next_attempt_at=0')
        await scheduler.process_derived_jobs(temp_db)
        assert extraction.await_count == 2 and reflection.await_count == 1
    with sqlite3.connect(temp_db.db_path) as conn:
        assert conn.execute('SELECT COUNT(*) FROM derived_memory_jobs').fetchone()[0] == 0
    assert temp_db.get_session_summaries('chat')[0]['summary'] == 'A summary'


def test_semantic_chunks_keep_tail_and_retrieval_ignores_assistant_guesses_and_undone_turns(temp_db,tmp_path):
    temp_db.set_current_session(12345,'chat')
    temp_db.start_chat_turn('chat','turn')
    temp_db.add_chat_message('chat','user','My current job is engineering.',turn_id='turn')
    temp_db.complete_chat_turn('chat','turn',12345,'An assistant guess')
    vm = VectorMemoryManager(str(tmp_path/'vectors'))
    vm._initialized = True
    vm._vector_store = MagicMock()
    vm._tokenizer = SimpleNamespace(encode=lambda text,**kwargs: text.split(),decode=lambda tokens,**kwargs: ' '.join(tokens))
    text = 'word ' * 600 + 'important tail'
    chunks = vm.chunk_text(text)
    assert all(len(chunk.split()) <= 192 for chunk in chunks) and chunks[-1].endswith('important tail')
    documents = [(SimpleNamespace(page_content='False personal fact',metadata={'source_role':'assistant'}),.1),
                 (SimpleNamespace(page_content='My current job is engineering.',metadata={'source_role':'user','user_id':12345,'session_hash':'chat','turn_id':'turn','created_at':'2026-10-08'}),.9)]
    vm._vector_store.similarity_search_with_score.return_value = documents
    context = vm.retrieve_relevant_context(12345,'My current job',db_path=temp_db.db_path)
    assert 'engineering' in context and 'False personal' not in context
    temp_db.undo_chat_turn('chat','turn')
    assert vm.retrieve_relevant_context(12345,'My current job',db_path=temp_db.db_path) == ''


async def test_scheduled_routine_recovers_missed_minute_and_restart(temp_db):
    routine = {'id':1,'name':'Reading','is_enabled':1,'trigger_type':'schedule','schedule_time':'09:00'}
    with patch.object(temp_db,'get_user_routines',return_value=[routine]), patch.object(temp_db,'get_routine_session',return_value=None), patch.object(routine_scheduler,'now_ist_naive',return_value=datetime(2026,10,8,10)), patch.object(routine_scheduler,'is_quiet_hours',return_value=False), patch.object(routine_scheduler,'send_push',new=AsyncMock(return_value=0)) as push:
        await routine_scheduler.process_routine_schedules(temp_db,TaskService(temp_db.db_path))
        await routine_scheduler.process_routine_schedules(temp_db,TaskService(temp_db.db_path))
        assert push.await_count == 2
        with sqlite3.connect(temp_db.db_path) as conn:
            conn.execute("INSERT INTO push_deliveries(user_id,tag,proactive,status,created_at,delivery_day) VALUES (12345,'routine_1_2026-10-08',0,'sent',0,'2026-10-08')")
        await routine_scheduler.process_routine_schedules(temp_db,TaskService(temp_db.db_path))
        assert push.await_count == 2


def test_complete_backup_restores_verified_data_without_overwriting(tmp_path):
    project = tmp_path/'project'
    (project/'app/db/chroma').mkdir(parents=True)
    database = project/'app/db/memories.db'
    with sqlite3.connect(database) as conn:
        conn.execute('CREATE TABLE history(content TEXT)')
        conn.execute("INSERT INTO history VALUES ('Saved memory')")
    (project/'app/db/chroma/index.bin').write_bytes(b'original index')
    (project/'.env').write_text('SECRET=never-package-this')
    archive = backup_bundle(project,tmp_path/'backups')
    restored = Path(restore_bundle(archive,tmp_path/'restored'))
    assert (restored/'app/db/chroma/index.bin').read_bytes() == b'original index'
    assert not (restored/'.env').exists()
    with sqlite3.connect(restored/'app/db/memories.db') as conn:
        assert conn.execute('SELECT content FROM history').fetchone() == ('Saved memory',)
    with pytest.raises(FileExistsError):
        restore_bundle(archive,restored)

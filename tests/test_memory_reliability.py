import asyncio
import json
import sqlite3
from unittest.mock import AsyncMock

import pytest
from app.memory import memory_extractor as extractor
from app.scheduler import summarization_scheduler as scheduler


def memory_state(content='Likes concise answers'):
    return {'stable': [{'content': content, 'confidence': 0.9}], 'dynamic': [], 'pattern': []}


def add_messages(mm, count=12):
    mm.set_current_session(12345, 'chat')
    for i in range(count):
        mm.add_chat_message('chat', 'user' if i % 2 == 0 else 'ai', f'Message {i}')
    return mm.get_session_by_hash('chat')


def test_memory_update_is_validated_recoverable_and_rejects_stale_work(temp_db):
    temp_db.save_memories(12345, memory_state())
    before = temp_db.get_user_memories(12345)
    for invalid in ({}, {'stable': []}, memory_state(''), memory_state() | {'dynamic': [{'content': 'Bad score', 'confidence': float('nan')}]}):
        with pytest.raises(ValueError):
            temp_db.save_memories(12345, invalid)
        assert temp_db.get_user_memories(12345) == before
    with pytest.raises(ValueError):
        temp_db.save_memories(12345, {'stable': [], 'dynamic': [], 'pattern': []})
    changed = memory_state() | {'dynamic': [{'content': 'Building a mentor', 'confidence': 0.8}]}
    assert temp_db.save_memories(12345, changed, expected_memories=before)
    after = temp_db.get_user_memories(12345)
    assert after['stable'] == before['stable']  # ID and timestamps retained.
    assert not temp_db.save_memories(12345, memory_state('Stale result'), expected_memories=before)
    assert temp_db.get_user_memories(12345) == after
    with sqlite3.connect(temp_db.db_path) as conn:
        snapshot = json.loads(conn.execute('SELECT memories FROM memory_snapshots ORDER BY id DESC LIMIT 1').fetchone()[0])
    assert snapshot == before


@pytest.mark.asyncio
async def test_bad_summary_output_never_advances_cursor(temp_db, monkeypatch):
    session = add_messages(temp_db)
    for output in ('not JSON', '{"summary": 42, "title": "Broken"}', '{"title":"Broken"}'):
        monkeypatch.setattr(extractor.llm_router, 'get_response', AsyncMock(return_value=output))
        await scheduler.process_stale_session(session, temp_db)
        assert temp_db.get_session_summaries('chat') == []
        assert len(temp_db.get_unsummarized_messages('chat')) == 12
        assert len(temp_db.get_session_history('chat')) == 12
    monkeypatch.setattr(extractor.llm_router, 'get_response', AsyncMock(side_effect=TimeoutError()))
    assert await extractor.generate_summary_and_title([]) == {}


@pytest.mark.asyncio
async def test_summary_overlap_arrivals_same_second_and_manual_title(temp_db, monkeypatch):
    session = add_messages(temp_db)
    captured = temp_db.get_unsummarized_messages('chat')
    entered, release = asyncio.Event(), asyncio.Event()
    async def summary(*args, **kwargs):
        entered.set()
        await release.wait()
        return {'summary': 'Valid summary', 'title': 'Automatic title'}
    generator = AsyncMock(side_effect=summary)
    monkeypatch.setattr(scheduler, 'generate_summary_and_title', generator)
    memory = AsyncMock()
    monkeypatch.setattr(scheduler, 'extract_and_update_memories', memory)
    monkeypatch.setattr('app.services.reflection_agent.analyze_mentee_progress', AsyncMock())
    job = asyncio.create_task(scheduler.process_stale_session(session, temp_db))
    await entered.wait()
    await scheduler.process_stale_session(session, temp_db)
    late = temp_db.add_chat_message('chat', 'user', 'Arrived while summarizing')
    with sqlite3.connect(temp_db.db_path) as conn:
        conn.execute('UPDATE chat_messages SET created_at = ? WHERE id = ?', (captured[-1]['created_at'], late))
        conn.execute("UPDATE chat_sessions SET title = 'My title', manually_named = 1 WHERE session_hash = 'chat'")
    release.set()
    await job
    assert generator.await_count == 1
    assert temp_db.get_session_by_hash('chat')['title'] == 'My title'
    assert [m['id'] for m in temp_db.get_unsummarized_messages('chat')] == [late]
    history = temp_db.get_session_history('chat', include_archived=True)
    assert all(not m['archived'] for m in history if m['id'] >= captured[2]['id'])
    assert memory.await_count == 1


@pytest.mark.asyncio
async def test_deleted_summary_source_rejects_result(temp_db, monkeypatch):
    session = add_messages(temp_db, 2)
    temp_db.start_chat_turn('chat', 'turn')
    temp_db.add_chat_message('chat', 'user', 'Undo this', turn_id='turn')
    temp_db.add_chat_message('chat', 'ai', 'Answer', turn_id='turn')
    temp_db.finish_chat_turn('chat', 'turn')
    async def summary(*args, **kwargs):
        temp_db.undo_chat_turn('chat', 'turn')
        return {'summary': 'Contains removed text', 'title': 'Wrong title'}
    monkeypatch.setattr(scheduler, 'generate_summary_and_title', summary)
    memory = AsyncMock()
    monkeypatch.setattr(scheduler, 'extract_and_update_memories', memory)
    await scheduler.process_stale_session(session, temp_db)
    assert temp_db.get_session_summaries('chat') == []
    memory.assert_not_awaited()
    assert len(temp_db.get_session_history('chat')) == 2


def test_summary_cursor_waits_for_incomplete_turn(temp_db):
    add_messages(temp_db, 2)
    temp_db.start_chat_turn('chat', 'pending')
    temp_db.add_chat_message('chat', 'user', 'Waiting', turn_id='pending')
    temp_db.add_chat_message('chat', 'ai', 'Independent nudge')
    assert len(temp_db.get_unsummarized_messages('chat')) == 2
    temp_db.finish_chat_turn('chat', 'pending')
    assert len(temp_db.get_unsummarized_messages('chat')) == 4


@pytest.mark.asyncio
async def test_extractor_cannot_erase_or_overwrite_manual_memory_edit(temp_db, monkeypatch):
    session = add_messages(temp_db, 2)
    temp_db.save_memories(12345, memory_state())
    before = temp_db.get_user_memories(12345)
    monkeypatch.setattr(extractor.llm_router, 'get_response', AsyncMock(return_value='{"meta_prompt":"New notes"}'))
    await extractor.extract_and_update_memories(12345, [], temp_db)
    assert temp_db.get_user_memories(12345) == before
    async def response(**kwargs):
        temp_db.update_memory(before['stable'][0]['id'], 'User corrected this')
        return json.dumps({'meta_prompt': 'New notes', 'memories': memory_state('Old inference')})
    monkeypatch.setattr(extractor.llm_router, 'get_response', response)
    await extractor.extract_and_update_memories(12345, temp_db.get_unsummarized_messages('chat'), temp_db, session_hash='chat')
    assert temp_db.get_user_memories(12345)['stable'][0]['content'] == 'User corrected this'
    assert temp_db.get_user_profile(12345)['meta_prompt'] == ''



def test_late_undo_invalidates_a_summary_that_contains_the_turn(temp_db):
    add_messages(temp_db, 2)
    temp_db.start_chat_turn('chat', 'turn')
    temp_db.add_chat_message('chat', 'user', 'Remove me', turn_id='turn')
    temp_db.add_chat_message('chat', 'ai', 'Answer', turn_id='turn')
    temp_db.finish_chat_turn('chat', 'turn')
    messages = temp_db.get_unsummarized_messages('chat')
    profile = temp_db.get_cognitive_profile(12345)
    assert temp_db.save_background_reflection(12345, 'chat', messages, profile, 'Coaching based on removed turn', '["Question"]', 'Removed insight')
    assert temp_db.save_conversation_summary(12345, 'chat', 'Includes remove me', len(messages), messages[0]['created_at'], messages[-1]['created_at'], source_messages=messages, keep_recent=1)
    temp_db.undo_chat_turn('chat', 'turn')
    assert temp_db.get_session_summaries('chat') == []
    assert len(temp_db.get_unsummarized_messages('chat')) == 2
    assert len(temp_db.get_session_history('chat')) == 2
    assert temp_db.get_mentor_reflections(12345) == []
    assert temp_db.get_cognitive_profile(12345)['coaching_strategy'] == ''


def test_memory_provenance_and_reviewed_restore_reject_stale_edits(temp_db):
    memory_id = temp_db.add_single_memory(12345, 'stable', 'I work in finance.')
    temp_db.update_memory(memory_id, 'I am a software engineer.')
    preview = temp_db.get_memory_snapshots(12345)
    earlier = preview['snapshots'][0]
    assert earlier['memories']['stable'][0]['content'] == 'I work in finance.'
    assert temp_db.get_user_memories(12345)['stable'][0]['source_kind'] == 'owner'
    temp_db.update_memory(memory_id, 'Current owner correction')
    with pytest.raises(ValueError, match='changed'):
        temp_db.restore_memory_snapshot(12345, earlier['id'], preview['version'])
    fresh = temp_db.get_memory_snapshots(12345)
    assert temp_db.restore_memory_snapshot(12345, earlier['id'], fresh['version'])
    assert temp_db.get_user_memories(12345)['stable'][0]['content'] == 'I work in finance.'
    assert temp_db.get_memory_snapshots(12345)['snapshots'][0]['memories']['stable'][0]['content'] == 'Current owner correction'
    with pytest.raises(LookupError):
        temp_db.restore_memory_snapshot(12345, 999999, temp_db.get_memory_snapshots(12345)['version'])

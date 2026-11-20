"""Browsing the complete transcript does not enlarge every model request."""
import sqlite3
from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient
import app.main as main


def test_cursor_pages_include_archives_without_duplicates_on_new_arrivals(temp_db, monkeypatch):
    monkeypatch.setattr(main, 'memory_manager', temp_db)
    for i in range(205):
        temp_db.add_chat_message('chat', 'user', f'Message {i}')
    temp_db.archive_old_messages('chat', keep_recent=10)
    client = TestClient(main.app)
    first = client.get('/api/sessions/chat/history').json()
    assert len(first['history']) == 100 and first['has_more']
    temp_db.add_chat_message('chat', 'user', 'New arrival')
    second = client.get('/api/sessions/chat/history', params={'before_id': first['next_before_id']}).json()
    third = client.get('/api/sessions/chat/history', params={'before_id': second['next_before_id']}).json()
    rows = third['history'] + second['history'] + first['history']
    assert [m['content'] for m in rows] == [f'Message {i}' for i in range(205)]
    assert len({m['id'] for m in rows}) == 205 and not third['has_more']
    assert rows[0]['archived'] is True
    assert client.get('/api/sessions/chat/history?limit=201').status_code == 422
    assert client.get('/api/sessions/chat/history?before_id=-1').status_code == 422


def test_recent_context_survives_archiving_but_does_not_send_entire_transcript(temp_db):
    for i in range(200):
        temp_db.add_chat_message('chat', 'user' if i % 2 == 0 else 'ai', f'Turn {i} ' + 'word ' * 50)
    temp_db.archive_old_messages('chat', keep_recent=2)
    recent = temp_db.select_history('chat', token_budget=400)
    assert len(recent) > 2 and len(recent) < 200
    assert recent[-1]['content'].startswith('Turn 199')
    assert any(m['archived'] for m in recent)


def test_relevant_excerpts_are_user_scoped_dated_and_exclude_recent_or_unfinished_turns(temp_db):
    temp_db.set_current_session(1, 'mine')
    temp_db.set_current_session(2, 'other')
    old = temp_db.add_chat_message('mine', 'user', 'I use Python for the astronomy project.')
    correction = temp_db.add_chat_message('mine', 'user', 'Correction: the astronomy project now uses Rust.')
    recent = temp_db.add_chat_message('mine', 'user', 'Recent astronomy question')
    temp_db.add_chat_message('mine', 'ai', 'You have a degree in astronomy.')
    temp_db.add_chat_message('other', 'user', 'Private astronomy fact from another owner')
    temp_db.start_chat_turn('mine', 'unfinished')
    temp_db.add_chat_message('mine', 'user', 'Unfinished astronomy message', turn_id='unfinished')
    temp_db.archive_old_messages('mine', keep_recent=1)
    found = temp_db.get_relevant_history(1, 'astronomy', [recent])
    assert f'User message {old}' in found and f'User message {correction}' in found
    assert found.index('Correction:') < found.index('I use Python')
    assert 'Recent astronomy' not in found and 'degree in astronomy' not in found
    assert 'another owner' not in found and 'Unfinished' not in found
    assert temp_db.get_relevant_history(1, 'unrelatedtopic') == ''
    with sqlite3.connect(temp_db.db_path) as conn:
        assert conn.execute('SELECT COUNT(*) FROM chat_messages').fetchone()[0] == 6


async def test_chat_uses_relevant_older_excerpts_without_resending_all_history(temp_db, monkeypatch):
    temp_db.set_current_session(12345, 'old')
    temp_db.add_chat_message('old', 'user', 'My telescope is a Celestron.')
    temp_db.set_current_session(12345, 'current')
    monkeypatch.setattr(main, 'memory_manager', temp_db)
    vector = MagicMock()
    monkeypatch.setattr(main, 'vector_memory', vector)
    monkeypatch.setattr(main.settings, 'ACC_ENABLED', False)
    monkeypatch.setattr(main.CognitiveAnalyzer, 'analyze_state', AsyncMock(return_value={}))
    prompts = []
    async def reply(**kwargs):
        prompts.append(kwargs)
        yield 'Short answer'
    monkeypatch.setattr(main.llm_router, 'get_response_stream', reply)
    result = await main.chat_stream(main.ChatStreamRequest(session_hash='current', message='Which telescope do I use?'))
    _ = [chunk async for chunk in result.body_iterator]
    assert 'My telescope is a Celestron.' in prompts[0]['system_prompt']
    assert prompts[0]['chat_history'] == []
    vector.retrieve_relevant_context.assert_not_called()

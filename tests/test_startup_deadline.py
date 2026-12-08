import asyncio
from unittest.mock import AsyncMock, MagicMock
import pytest
from fastapi import HTTPException
import app.main as main


async def test_preparation_timeout_returns_504_and_releases_the_session(temp_db, monkeypatch):
    monkeypatch.setattr(main, 'memory_manager', temp_db)
    monkeypatch.setattr(main.settings, 'CHAT_STARTUP_TIMEOUT_SECONDS', .05)
    async def slow(*args, **kwargs):
        await asyncio.sleep(1)
    monkeypatch.setattr(main.CognitiveAnalyzer, 'analyze_state', slow)
    monkeypatch.setattr(main, 'vector_memory', MagicMock())
    with pytest.raises(HTTPException) as error:
        await main.chat_stream(main.ChatStreamRequest(session_hash='timeout', turn_id='prep', message='Remind me to stretch tomorrow at 9'))
    assert error.value.status_code == 504
    assert 'timeout' not in main._active_streams


@pytest.mark.parametrize('starts', [False, True])
async def test_only_first_answer_text_is_deadlined(temp_db, monkeypatch, starts):
    monkeypatch.setattr(main, 'memory_manager', temp_db)
    monkeypatch.setattr(main, 'vector_memory', MagicMock())
    monkeypatch.setattr(main.CognitiveAnalyzer, 'analyze_state', AsyncMock(return_value={}))
    async def stream(**kwargs):
        if starts: yield 'First text'
        else: yield ' '
        await asyncio.sleep(.08)
        yield ' Complete answer'
    monkeypatch.setattr(main.llm_router, 'get_response_stream', stream)
    monkeypatch.setattr(main.settings, 'CHAT_STARTUP_TIMEOUT_SECONDS', .05)
    monkeypatch.setattr(main, 'perf_counter', lambda: 0)
    # Isolate first-text timing from preparation; preparation has its own regression above.
    response = await main._prepare_chat_stream(main.ChatStreamRequest(session_hash='second', turn_id='second', message='Explain this'), 0)
    chunks = ''.join([chunk async for chunk in response.body_iterator])
    if starts:
        assert 'First text Complete answer' in chunks and '[STREAM_END]' in chunks
    else:
        assert '[ERROR]' in chunks and 'startup_timeout' in chunks and '[STREAM_END]' not in chunks
        assert [m['role'] for m in temp_db.get_session_history('second')] == ['user']


async def test_retry_reuses_user_message_and_reminder_and_reports_original_saved_time(temp_db, monkeypatch):
    monkeypatch.setattr(main, 'memory_manager', temp_db)
    monkeypatch.setattr(main, 'vector_memory', MagicMock())
    monkeypatch.setattr(main.settings, 'CHAT_STARTUP_TIMEOUT_SECONDS', 30)
    text = 'Remind me to stretch tomorrow at 9'
    state = {'extracted_task': {'title': 'Stretch', 'schedule_time': '2026-10-08 09:00:00', 'request_quote': text, 'auto_execute': True}}
    monkeypatch.setattr(main.CognitiveAnalyzer, 'analyze_state', AsyncMock(return_value=state))
    async def empty(**kwargs):
        if False: yield ''
    monkeypatch.setattr(main.llm_router, 'get_response_stream', empty)
    response = await main.chat_stream(main.ChatStreamRequest(session_hash='retry', turn_id='same', message=text))
    assert 'startup_failed' in ''.join([chunk async for chunk in response.body_iterator])
    state['extracted_task'].update(auto_execute=True, request_quote=text, schedule_time='2026-10-09 09:00:00')
    async def success(**kwargs): yield 'Reminder saved'
    monkeypatch.setattr(main.llm_router, 'get_response_stream', success)
    response = await main.chat_stream(main.ChatStreamRequest(session_hash='retry', turn_id='same', message=text, retry=True))
    _ = [chunk async for chunk in response.body_iterator]
    history = temp_db.get_session_history('retry')
    assert [m['role'] for m in history] == ['user', 'ai']
    assert history[-1]['task_proposal']['schedule_time'] == '2026-10-08 09:00:00'
    from app.services.task_service import TaskService
    assert len(TaskService(temp_db.db_path).get_tasks(12345)) == 1
    assert not temp_db.start_chat_turn('retry', 'same', retry_message=text)


def test_retry_does_not_change_question_or_duplicate_today_rule(temp_db):
    temp_db.start_chat_turn('chat', 'same')
    temp_db.add_chat_message('chat', 'user', 'Original', turn_id='same')
    assert not temp_db.start_chat_turn('chat', 'same', retry_message='Changed')
    assert temp_db.start_chat_turn('chat', 'same', retry_message='Original')
    temp_db.add_chat_message('chat', 'user', 'Original', turn_id='same')
    assert len(temp_db.get_session_history('chat')) == 1
    one = temp_db.create_mentor_directive(1, 'Work on the project')
    two = temp_db.create_mentor_directive(1, ' work on the project ')
    assert one['id'] == two['id']


async def test_research_planning_has_more_time_than_ordinary_chat(temp_db, monkeypatch):
    monkeypatch.setattr(main, 'memory_manager', temp_db)
    monkeypatch.setattr(main.settings, 'CHAT_STARTUP_TIMEOUT_SECONDS', .05)
    async def plan(*args, **kwargs):
        await asyncio.sleep(.08)
        return {'title': 'Research plan', 'sub_queries': []}
    monkeypatch.setattr('app.services.research_service.generate_research_plan', plan)
    response = await main.chat_stream(main.ChatStreamRequest(session_hash='research', turn_id='plan', message='Research this', deep_search=True))
    assert '[RESEARCH_PLAN]' in ''.join([chunk async for chunk in response.body_iterator])
    assert temp_db.get_chat_turn_status('research', 'plan') == 'planned'


async def test_ordinary_conversation_skips_the_analysis_call(temp_db, monkeypatch):
    monkeypatch.setattr(main, 'memory_manager', temp_db)
    monkeypatch.setattr(main, 'vector_memory', MagicMock())
    monkeypatch.setattr(main.settings, 'ACC_ENABLED', False)
    analyzer = AsyncMock(return_value={})
    monkeypatch.setattr(main.CognitiveAnalyzer, 'analyze_state', analyzer)
    prompts = []
    async def reply(**kwargs):
        prompts.append(kwargs['system_prompt'])
        yield 'I hear you.'
    monkeypatch.setattr(main.llm_router, 'get_response_stream', reply)
    response = await main.chat_stream(main.ChatStreamRequest(session_hash='talk', turn_id='talk', message='I felt really low today'))
    _ = [chunk async for chunk in response.body_iterator]
    analyzer.assert_not_awaited()
    assert 'Analysis unavailable' not in prompts[0] and 'Understand the whole message first' in prompts[0]
    response = await main.chat_stream(main.ChatStreamRequest(session_hash='talk', turn_id='goal', message='Add a goal to sleep by 11'))
    _ = [chunk async for chunk in response.body_iterator]
    analyzer.assert_awaited_once()

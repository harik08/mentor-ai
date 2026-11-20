from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch
import sqlite3
from app.accountability import engine, store, tracker
from app.accountability.context_packet import build_state_packet
from app.services.cognitive_analyzer import CognitiveAnalyzer
from app.utils.tz import parse_timestamp


def test_previous_turn_time_utc_conversion_and_due_later(temp_db):
    with sqlite3.connect(temp_db.db_path) as conn:
        conn.execute("INSERT INTO chat_sessions(session_hash,user_id) VALUES ('time-test',12345)")
        conn.execute("INSERT INTO chat_messages(session_hash,role,content,created_at,turn_id) VALUES ('time-test','user','Earlier','2026-10-08 02:30:00','old')")
        conn.execute("INSERT INTO chat_messages(session_hash,role,content,created_at,turn_id) VALUES ('time-test','user','Retry','2026-10-08 04:30:00','current')")
    previous = store.get_last_user_message_at(12345, temp_db.db_path, exclude_turn_id='current')
    assert previous == '2026-10-08 02:30:00'
    assert parse_timestamp(previous, naive_timezone=timezone.utc).hour == 8
    store.create_commitment(12345, 'Tonight', time_of_day='20:00', start_date='2026-10-08', db_path=temp_db.db_path)
    state = engine.compute_state(12345, now_ist=datetime(2026, 10, 8, 10), db_path=temp_db.db_path, previous_interaction_at=previous)
    assert state.last_checkin_hours == 2
    assert state.due_today[0]['timing'] == 'later'
    assert 'DUE LATER: Tonight' in build_state_packet(12345, state)
    assert 'DUE NOW:' not in build_state_packet(12345, state)
    assert tracker.instance_due_datetime({'due_date': '2026-10-08', 'due_time': '01:00'}) == datetime(2026, 10, 9, 1)


async def test_greetings_still_receive_the_chosen_extra_analysis():
    with patch('app.services.cognitive_analyzer.llm_router.get_response', new=AsyncMock(return_value='{"recommended_mode":"casual_chat","mode_confidence":0.95}')) as call:
        state = await CognitiveAnalyzer.analyze_state('Hello', [], temporal_context='Current time: 10 am IST')
    call.assert_awaited_once()
    assert 'Current time: 10 am IST' in call.call_args.kwargs['user_message']
    assert state['recommended_mode'] == 'casual_chat'

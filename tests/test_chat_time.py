"""The mentor knows when each message was sent, in the owner's own day (IST, 4 AM to 4 AM)."""
import json
import sqlite3
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest

from app.memory import message_reader, portrait
from app.prompts.dynamic_prompt import _talked_about_day_today, generate_dynamic_prompt
from app.utils import chat_time
from app.utils.temporal_context import get_temporal_summary

NOW = datetime(2026, 12, 23, 10, 0)          # Wednesday, 10 AM IST


def utc(ist):
    return (ist - timedelta(hours=5, minutes=30)).strftime("%Y-%m-%d %H:%M:%S")


def test_late_night_utc_time_is_shown_on_the_right_indian_day():
    # Stored as 19:42 on the 22nd in UTC, but it was 1:12 AM on the 23rd for the owner.
    assert chat_time.when("2026-12-22 19:42:00", NOW) == "last night, Wed 23 Dec, 1:12 AM"


@pytest.mark.parametrize("moment,label", [
    (datetime(2026, 12, 23, 8, 0), "today"),
    (datetime(2026, 12, 22, 22, 0), "last night"),
    (datetime(2026, 12, 22, 14, 0), "yesterday"),
    (datetime(2026, 12, 22, 2, 0), "2 days ago"),      # 2 AM still belonged to the 21st
    (datetime(2026, 12, 20, 14, 0), "3 days ago"),
])
def test_relative_day(moment, label):
    assert chat_time.relative_day(moment, NOW) == label


def test_after_midnight_is_still_the_same_evening():
    one_am = datetime(2026, 12, 23, 1, 0)
    assert chat_time.relative_day(datetime(2026, 12, 22, 23, 0), one_am) == "today"
    assert "still Tuesday night" in chat_time.today_line(one_am)
    assert "'tomorrow' most likely means Wednesday" in chat_time.today_line(one_am)
    assert chat_time.today_line(NOW) == ""


@pytest.mark.parametrize("last,expected", [
    (NOW - timedelta(minutes=10), ""),
    (NOW - timedelta(hours=4), "[LATER THE SAME DAY: 4 hours"),
    (datetime(2026, 12, 22, 23, 0), "[A NEW DAY: 11 hours"),
    (NOW - timedelta(days=3), "[RE-ENTRY: 3 DAYS LATER"),
    (NOW + timedelta(minutes=5), ""),
])
def test_gap_note(last, expected):
    note = chat_time.gap_note(utc(last), NOW)
    assert note.startswith(expected) and bool(note) == bool(expected)


def test_crossing_four_am_mid_conversation_is_not_a_gap():
    assert chat_time.gap_note(utc(datetime(2026, 12, 23, 3, 55)), datetime(2026, 12, 23, 4, 10)) == ""
    assert chat_time.gap_note(None, NOW) == chat_time.gap_note("garbage", NOW) == ""


def test_history_is_stamped_on_the_persons_messages_only_and_not_changed_in_place():
    history = [
        {"role": "user", "content": "so tired", "created_at": utc(datetime(2026, 12, 22, 20, 0))},
        {"role": "ai", "content": "sleep early", "created_at": utc(datetime(2026, 12, 22, 20, 1))},
        {"role": "user", "content": "back", "created_at": utc(datetime(2026, 12, 23, 9, 30))},
        {"role": "user", "content": "no time stored"},
    ]
    stamped = chat_time.stamp_history(history, NOW)
    assert stamped[0]["content"] == "[yesterday, Tue 22 Dec, 8:00 PM]\nso tired"
    assert stamped[1]["content"] == "sleep early" and stamped[3]["content"] == "no time stored"
    assert stamped[2]["content"] == "[today, Wed 23 Dec, 9:30 AM | 13 hours after the message before it, a new day]\nback"
    assert history[0]["content"] == "so tired"
    assert chat_time.stamp_latest("hey", history, NOW) == "[now, Wed 23 Dec, 10:00 AM]\nhey"
    assert chat_time.stamp_latest("hey", history[:2], NOW).startswith(
        "[now, Wed 23 Dec, 10:00 AM | 13 hours after the message before it, a new day; what they did in between is unknown")


def test_long_silence_is_noticed_inside_an_ongoing_chat(temp_db):
    history = [{"role": "user", "content": "a"}, {"role": "ai", "content": "b"}] * 3
    with patch("app.utils.chat_time.now_ist_naive", return_value=NOW):
        prompt = generate_dynamic_prompt(user_id=12345, memory_manager=temp_db, per_chat_history=history,
                                         previous_interaction_at=utc(datetime(2026, 12, 22, 23, 0)))
    assert "[A NEW DAY: 11 hours" in prompt


def test_day_told_before_midnight_still_counts_after_midnight(temp_db):
    temp_db.set_current_session(12345, "chat")
    with sqlite3.connect(temp_db.db_path) as conn:
        conn.execute("INSERT INTO chat_messages(session_hash,role,content,created_at) VALUES ('chat','user',?,?)",
                     ("today I went to work and then met a friend for dinner", utc(datetime(2026, 12, 22, 23, 0))))
    with patch("app.utils.tz.now_ist_naive", return_value=datetime(2026, 12, 23, 1, 0)):
        assert _talked_about_day_today(temp_db, 12345, exclude_latest=False)
    with patch("app.utils.tz.now_ist_naive", return_value=NOW):
        assert not _talked_about_day_today(temp_db, 12345, exclude_latest=False)


def test_summary_does_not_call_two_days_ago_yesterday(temp_db):
    with patch("app.utils.temporal_context.get_ist_now", return_value=NOW):
        text = get_temporal_summary(12345, utc(datetime(2026, 12, 21, 12, 0)), temp_db.db_path)
    assert "1 day 22 hours ago" in text and "2 days ago, Monday 21 Dec" in text and "Yesterday" not in text


def test_looked_up_messages_use_indian_time(temp_db):
    temp_db.set_current_session(12345, "chat")
    with sqlite3.connect(temp_db.db_path) as conn:
        conn.execute("INSERT INTO chat_messages(session_hash,role,content,created_at) VALUES ('chat','user','astronomy night','2026-12-22 19:42:00')")
    found = temp_db.get_relevant_history(12345, "astronomy")
    assert "Wed 23 Dec, 1:12 AM" in found and "19:42" not in found


async def test_reader_is_told_the_time():
    with patch.object(message_reader.llm_router, "get_response", new=AsyncMock(return_value="notes")) as call:
        await message_reader.read_message("word " * 50, time_context="TIME NOW: Wed 23 Dec, 10:00 AM IST.")
    assert call.call_args.kwargs["user_message"].startswith("TIME NOW: Wed 23 Dec")


async def test_portrait_learner_sees_when_things_were_said(temp_db):
    temp_db.set_current_session(12345, "chat")
    with sqlite3.connect(temp_db.db_path) as conn:
        conn.execute("INSERT INTO chat_messages(session_hash,role,content,created_at) VALUES ('chat','user','exam tomorrow','2026-12-22 19:42:00')")
    with patch.object(portrait.llm_router, "get_response", new=AsyncMock(return_value=json.dumps({"whats_going_on": ["exam"]}))) as call:
        assert await portrait.learn(temp_db.db_path, 12345)
    prompt = call.call_args.kwargs["system_prompt"]
    assert "Wed 23 Dec, 1:12 AM] Person: exam tomorrow" in prompt and "write the actual date" in prompt

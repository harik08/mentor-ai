"""tests/test_suggestions.py — mentor suggestions, goal management, day opener and the conversation prompt."""
import asyncio
import json
import sqlite3
from datetime import date, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

import app.main as app_main
from app.accountability import store, tracker
from app.memory import day_opener, suggestions
from app.prompts.dynamic_prompt import BASE_PROMPT, generate_dynamic_prompt

USER = 12345
DAY = "2026-11-26"
LONG = "I really want to start running every morning and I need to book a dentist appointment"


@pytest.fixture
def db(temp_db, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", temp_db.db_path)
    monkeypatch.setattr(tracker, "accountability_day", lambda now=None: DAY)
    suggestions._undone.clear()
    return temp_db


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setattr(app_main, "memory_manager", db)
    c = TestClient(app_main.app)
    c.db = db
    return c


def llm(monkeypatch, payload):
    mock = AsyncMock(return_value=payload if isinstance(payload, str) else json.dumps(payload))
    monkeypatch.setattr(suggestions.llm_router, "get_response", mock)
    return mock


def item(kind="habit", title="Run every morning", **extra):
    base = {"kind": kind, "title": title, "why": "You said you want to run.", "category": "Health",
            "due_date": "", "time_of_day": "", "for_goal": ""}
    base.update(extra)
    return base


def detect(db, message=LONG, history=None, turn="t1"):
    return asyncio.run(suggestions.detect(USER, message, history or [], db.db_path, turn))


def make(db, **kw):
    fields = dict(kind="habit", title="Stretch", why="", category="", due_date="", time_of_day="", goal_id=None,
                  source_quote="", turn_id="t0")
    fields.update(kw)
    return suggestions._store_new(USER, [fields], fields["turn_id"], db.db_path)[0]


# -- detection: validation, dedup, caps ---------------------------------------
def test_detect_validates_and_stores(db, monkeypatch):
    future = (date.today() + timedelta(days=30)).isoformat()
    goal = db.add_user_goal(USER, "Get fit", "Health")
    llm(monkeypatch, {"suggestions": [
        item("habit", "  Run every   morning ", due_date="nonsense", time_of_day="7:5", for_goal="get fit"),
        item("bogus", "Something"), item("task", ""),
        item("task", "Book dentist", due_date=future, time_of_day="09:30")]})
    out = detect(db)
    assert [s["title"] for s in out] == ["Run every morning", "Book dentist"]
    first, second = out
    assert first["due_date"] == "" and first["time_of_day"] == ""
    assert first["goal_id"] == goal and first["goal_title"] == "Get fit" and first["status"] == "pending"
    assert (second["due_date"], second["time_of_day"], second["goal_id"], second["goal_title"]) == (future, "09:30", None, "")
    assert first["source_quote"] == LONG[:200]
    assert set(first) == {"id", "kind", "title", "why", "category", "due_date", "time_of_day", "goal_id", "goal_title",
                          "status", "source_quote", "created_at", "result_id", "result_type"}


def test_detect_skips_short_messages_and_failures(db, monkeypatch):
    mock = llm(monkeypatch, {"suggestions": [item()]})
    assert detect(db, "ok sure thanks") == []
    mock.assert_not_awaited()
    monkeypatch.setattr(suggestions.llm_router, "get_response", AsyncMock(side_effect=RuntimeError("boom")))
    assert detect(db) == []
    llm(monkeypatch, "not json at all")
    assert detect(db) == []


def test_detect_dedups_against_goals_commitments_pending_and_in_batch(db, monkeypatch):
    db.add_user_goal(USER, "Learn Spanish", "Learning")
    store.create_commitment(USER, "Meditate", start_date="2026-11-01", db_path=db.db_path)
    make(db, title="Drink more water")
    llm(monkeypatch, {"suggestions": [
        item("goal", "Learn Spanish"), item("habit", "Meditate"), item("habit", "Drink more water"),
        item("habit", "Journal at night"), item("habit", "Journal at night")]})
    assert [s["title"] for s in detect(db)] == ["Journal at night"]


def test_per_turn_pending_and_daily_caps(db, monkeypatch):
    llm(monkeypatch, {"suggestions": [item(title="Run every morning"), item(title="Book the dentist", kind="task"), item(title="Save for a house", kind="goal")]})
    assert len(detect(db)) == 2                      # at most 2 per turn
    llm(monkeypatch, {"suggestions": [item(title="Learn guitar basics"), item(title="Cook dinner at home")]})
    assert len(detect(db)) == 2                      # 4 pending now
    mock = llm(monkeypatch, {"suggestions": [item(title="Visit grandmother")]})
    assert detect(db) == []                          # 4 pending is the cap
    mock.assert_not_awaited()
    # Daily cap: decide the pending ones, then only 2 more may be created today (6 per day).
    for s in suggestions.list_suggestions(db.db_path, USER, "pending"):
        suggestions.snooze(db.db_path, USER, s["id"])
    llm(monkeypatch, {"suggestions": [item(title="Meditate before bed"), item(title="Renew my passport"), item(title="Sketch on weekends")]})
    assert len(detect(db)) == 2
    for s in suggestions.list_suggestions(db.db_path, USER, "pending"):
        suggestions.dismiss(db.db_path, USER, s["id"])
    mock = llm(monkeypatch, {"suggestions": [item(title="Write a thank-you letter")]})
    assert detect(db) == []
    mock.assert_not_awaited()


def test_prompt_carries_context_as_data(db, monkeypatch):
    db.add_user_goal(USER, "Get fit", "Health")
    mock = llm(monkeypatch, {"suggestions": []})
    detect(db, history=[{"role": "ai", "content": "How was work?"}, {"role": "user", "content": "Long day"}])
    kwargs = mock.await_args.kwargs
    assert "Get fit [active]" in kwargs["system_prompt"] and "2026-" in kwargs["system_prompt"]
    assert "Mentor: How was work?" in kwargs["user_message"] and "Owner (latest message)" in kwargs["user_message"]
    assert kwargs["max_tokens"] == 500 and kwargs["response_format"] == {"type": "json_object"}


def test_start_for_turn_skips_temporary_and_short(db):
    assert suggestions.start_for_turn(USER, "t", "temporary", LONG, [], db.db_path) is None

    async def go():
        assert suggestions.start_for_turn(USER, "t", "s", "hi there", [], db.db_path) is None
    asyncio.run(go())


# -- accept / dismiss / snooze -------------------------------------------------
def test_accept_goal_creates_mentor_goal_with_why_and_edits(client):
    s = make(client.db, kind="goal", title="Run a 10k", why="You want to be fit.", category="Health")
    r = client.post(f"/api/suggestions/{s['id']}/accept", json={"title": "Run a 10k in spring", "due_date": "2027-04-01"})
    assert r.status_code == 200
    body = r.json()
    goal = client.db.get_user_goal(body["goal_id"])
    assert (goal["title"], goal["source"], goal["why"], goal["due_date"], goal["category"]) == (
        "Run a 10k in spring", "mentor", "You want to be fit.", "2027-04-01", "Health")
    assert body["suggestion"]["status"] == "accepted" and body["suggestion"]["result_type"] == "goal"
    assert body["suggestion"]["result_id"] == body["goal_id"]


def test_accept_habit_and_task_create_commitments(client):
    goal = client.db.add_user_goal(USER, "Get fit", "Health")
    habit = make(client.db, kind="habit", title="Morning run", time_of_day="06:30", goal_id=goal)
    body = client.post(f"/api/suggestions/{habit['id']}/accept").json()
    c = store.get_commitment(body["commitment_id"], db_path=client.db.db_path)
    assert (c["kind"], c["source"], c["goal_id"], c["time_of_day"], c["start_date"], c["is_active"]) == (
        "habit", "mentor", goal, "06:30", DAY, 1)
    assert json.loads(c["schedule_json"]) == {"freq": "daily"}
    assert any(i["commitment_id"] == c["id"] for i in tracker.get_day_view(USER, db_path=client.db.db_path)["items"])

    task = make(client.db, kind="task", title="Book dentist", due_date="2026-12-01")
    body = client.post(f"/api/suggestions/{task['id']}/accept").json()
    c = store.get_commitment(body["commitment_id"], db_path=client.db.db_path)
    assert (c["kind"], c["source"], c["start_date"], c["deadline_date"]) == ("task", "mentor", "2026-12-01", "2026-12-01")
    assert json.loads(c["schedule_json"]) == {"freq": "once"}
    assert body["suggestion"]["result_type"] == "commitment"

    undated = make(client.db, kind="task", title="Call the bank")
    c = store.get_commitment(client.post(f"/api/suggestions/{undated['id']}/accept").json()["commitment_id"], db_path=client.db.db_path)
    assert (c["start_date"], c["deadline_date"]) == (DAY, "")


def test_accept_can_change_kind_and_errors(client):
    s = make(client.db, kind="goal", title="Read more")
    body = client.post(f"/api/suggestions/{s['id']}/accept", json={"kind": "habit"}).json()
    assert body["suggestion"]["kind"] == "habit" and "commitment_id" in body
    assert client.post(f"/api/suggestions/{s['id']}/accept").status_code == 409
    assert client.post("/api/suggestions/9999/accept").status_code == 404
    assert client.post("/api/suggestions/9999/dismiss").status_code == 404


def test_dismiss_prevents_resuggesting_that_title(client, monkeypatch):
    s = make(client.db, title="Cold showers")
    r = client.post(f"/api/suggestions/{s['id']}/dismiss", json={"forever": True})
    assert r.json()["status"] == "dismissed"
    with sqlite3.connect(client.db.db_path) as conn:
        assert conn.execute("SELECT never_again FROM mentor_suggestions WHERE id=?", (s["id"],)).fetchone()[0] == 1
    plain = make(client.db, title="Wake at five")
    assert client.post(f"/api/suggestions/{plain['id']}/dismiss").json()["status"] == "dismissed"
    llm(monkeypatch, {"suggestions": [item(title="Cold showers"), item(title="Wake at five"), item(title="Walk after lunch")]})
    assert [x["title"] for x in detect(client.db)] == ["Walk after lunch"]


def test_snooze_hides_until_next_day_then_returns(client, monkeypatch):
    s = make(client.db, title="Plan the week")
    assert client.post(f"/api/suggestions/{s['id']}/snooze").json()["status"] == "snoozed"
    assert client.get("/api/suggestions?status=pending").json() == []
    assert [x["status"] for x in client.get("/api/suggestions?status=snoozed").json()] == ["snoozed"]
    monkeypatch.setattr(tracker, "accountability_day", lambda now=None: "2026-11-27")
    back = client.get("/api/suggestions?status=pending").json()
    assert [x["id"] for x in back] == [s["id"]] and back[0]["status"] == "pending"
    assert client.get("/api/suggestions").json()[0]["id"] == s["id"]


def test_list_is_newest_first_with_status_filter(client):
    a, b = make(client.db, title="First one"), make(client.db, title="Second one")
    client.post(f"/api/suggestions/{a['id']}/dismiss")
    assert [x["id"] for x in client.get("/api/suggestions").json()] == [b["id"], a["id"]]
    assert [x["id"] for x in client.get("/api/suggestions?status=pending").json()] == [b["id"]]


def test_undo_deletes_pending_only(db):
    pending = make(db, title="Pending one", turn_id="turn-x")
    decided = make(db, title="Decided one", turn_id="turn-x")
    suggestions.dismiss(db.db_path, USER, decided["id"])
    other = make(db, title="Other turn", turn_id="turn-y")
    suggestions.undo_turn("turn-x", db.db_path)
    ids = {s["id"] for s in suggestions.list_suggestions(db.db_path, USER)}
    assert pending["id"] not in ids and decided["id"] in ids and other["id"] in ids


def test_undo_while_detection_in_flight_removes_late_results(db, monkeypatch):
    llm(monkeypatch, {"suggestions": [item(title="Late habit")]})

    async def go():
        task = suggestions.start_for_turn(USER, "turn-z", "session", LONG, [], db.db_path)
        suggestions._undone.add("turn-z")
        return await suggestions.collect(task, timeout=5)
    assert asyncio.run(go()) == []
    assert suggestions.list_suggestions(db.db_path, USER) == []


# -- chat stream ----------------------------------------------------------------
@pytest.fixture
def chat(temp_db, monkeypatch):
    mock_vm = MagicMock()
    mock_vm.retrieve_relevant_context.return_value = ""
    monkeypatch.setattr(store, "DB_PATH", temp_db.db_path)
    with patch("app.main.memory_manager", temp_db), patch("app.main.vector_memory", mock_vm), \
            patch("app.scheduler.summarization_scheduler.check_and_summarize_active_session", new=AsyncMock()):
        yield TestClient(app_main.app)


def test_stream_emits_suggestions_event_before_done(chat, temp_db, monkeypatch):
    s = make(temp_db, title="Run every morning")

    async def stream(*a, **k):
        yield "Nice, tell me more."

    async def found():
        return [s]
    monkeypatch.setattr(suggestions, "start_for_turn", lambda *a, **k: asyncio.create_task(found()))
    with patch("app.main.llm_router.get_response_stream", side_effect=stream), \
            patch("app.services.cognitive_analyzer.CognitiveAnalyzer.analyze_state", new=AsyncMock(return_value={})):
        text = chat.post("/api/chat/stream", json={"message": LONG, "session_hash": "sess-sug", "event_stream": True}).text
    assert "event: suggestions\n" in text
    assert text.index("event: suggestions") < text.index("event: done")
    payload = json.loads(text.split("event: suggestions\ndata: ")[1].split("\n")[0])
    assert payload["suggestions"][0]["title"] == "Run every morning"


def test_stream_without_suggestions_has_no_event(chat):
    async def stream(*a, **k):
        yield "Hello."
    with patch("app.main.llm_router.get_response_stream", side_effect=stream), \
            patch("app.services.cognitive_analyzer.CognitiveAnalyzer.analyze_state", new=AsyncMock(return_value={})):
        text = chat.post("/api/chat/stream", json={"message": "Hello mentor", "session_hash": "sess-none", "event_stream": True}).text
    assert "event: suggestions" not in text and "event: done" in text


def test_undo_endpoint_removes_pending_suggestions(client):
    s = make(client.db, title="Undo me", turn_id="turn-undo")
    client.db.add_chat_message("chat-u", "user", "x")
    assert client.db.start_chat_turn("chat-u", "turn-undo")
    with patch("app.main.vector_memory", MagicMock()):
        assert client.post("/api/sessions/chat-u/revert", json={"turn_id": "turn-undo"}).status_code == 200
    assert client.get("/api/suggestions").json() == []


# -- goals ----------------------------------------------------------------------
def test_goal_pause_and_resume_only_touch_habits_paused_by_the_goal(client):
    db = client.db
    gid = db.add_user_goal(USER, "Get fit", "Health")
    a = store.create_commitment(USER, "Run", goal_id=gid, start_date="2026-11-01", db_path=db.db_path)
    b = store.create_commitment(USER, "Lift", goal_id=gid, start_date="2026-11-01", db_path=db.db_path)
    store.deactivate_commitment(b, db_path=db.db_path)           # off for its own reasons
    other = store.create_commitment(USER, "Read", start_date="2026-11-01", db_path=db.db_path)
    tracker.materialize_day(USER, db_path=db.db_path)

    assert client.put(f"/api/goals/{gid}", json={"status": "paused"}).status_code == 200
    state = lambda cid: store.get_commitment(cid, db_path=db.db_path)
    assert (state(a)["is_active"], state(a)["paused_by_goal"]) == (0, 1)
    assert (state(b)["is_active"], state(b)["paused_by_goal"]) == (0, 0)
    assert state(other)["is_active"] == 1
    goal = next(g for g in client.get("/api/goals").json()["goals"] if g["id"] == gid)
    assert goal["status"] == "paused" and goal["paused_at"]
    assert {h["id"]: h["is_active"] for h in goal["habits"]} == {a: 0, b: 0}
    titles = [i["title"] for i in tracker.get_day_view(USER, db_path=db.db_path)["items"]]
    assert "Run" not in titles and "Read" in titles

    client.put(f"/api/goals/{gid}", json={"status": "active"})
    assert (state(a)["is_active"], state(a)["paused_by_goal"]) == (1, 0)
    assert state(b)["is_active"] == 0
    titles = [i["title"] for i in tracker.get_day_view(USER, db_path=db.db_path)["items"]]
    assert "Run" in titles
    assert client.get("/api/goals").json()["goals"][0]["paused_at"] is None


def test_goal_archive_deactivates_habits(client):
    db = client.db
    gid = db.add_user_goal(USER, "Old dream", "Personal")
    a = store.create_commitment(USER, "Practice", goal_id=gid, start_date="2026-11-01", db_path=db.db_path)
    client.put(f"/api/goals/{gid}", json={"status": "archived"})
    c = store.get_commitment(a, db_path=db.db_path)
    assert (c["is_active"], c["paused_by_goal"]) == (0, 0)
    client.put(f"/api/goals/{gid}", json={"status": "active"})
    assert store.get_commitment(a, db_path=db.db_path)["is_active"] == 0   # archived habits stay off


def test_goal_status_validation_and_404(client):
    gid = client.db.add_user_goal(USER, "Anything", "Personal")
    assert client.put(f"/api/goals/{gid}", json={"status": "finished"}).status_code == 422
    assert client.put("/api/goals/9999", json={"status": "paused"}).status_code == 404
    assert client.delete("/api/goals/9999").status_code == 404
    for status_value in ("active", "paused", "completed", "archived"):
        assert client.put(f"/api/goals/{gid}", json={"status": status_value}).status_code == 200


def test_goal_edit_fields_and_new_columns(client):
    gid = client.db.add_user_goal(USER, "Write", "Personal", why="Love it", source="mentor")
    client.put(f"/api/goals/{gid}", json={"title": "Write daily", "due_date": "2027-01-01", "category": "Creative", "why": "It calms me"})
    goal = client.get("/api/goals").json()["goals"][0]
    assert (goal["title"], goal["due_date"], goal["category"], goal["why"], goal["source"], goal["habits"]) == (
        "Write daily", "2027-01-01", "Creative", "It calms me", "mentor", [])


def test_delete_goal_unlinks_but_keeps_commitments(client):
    db = client.db
    gid = db.add_user_goal(USER, "Temp", "Personal")
    c = store.create_commitment(USER, "Keep me", goal_id=gid, start_date="2026-11-01", db_path=db.db_path)
    assert client.delete(f"/api/goals/{gid}").status_code == 200
    row = store.get_commitment(c, db_path=db.db_path)
    assert row["goal_id"] is None and row["is_active"] == 1


def test_paused_goal_is_neither_active_nor_completed_in_game(client):
    from app.game import sync
    gid = client.db.add_user_goal(USER, "Pause me", "Personal")
    client.put(f"/api/goals/{gid}", json={"status": "paused"})
    goal = client.db.get_user_goal(gid)
    assert not sync._goal_is_done(goal, sync._goal_pct(goal))
    with sqlite3.connect(client.db.db_path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM user_goals WHERE status='active'").fetchone()[0] == 0


# -- day opener -----------------------------------------------------------------
def test_opener_falls_back_when_model_fails(client, monkeypatch):
    monkeypatch.setattr(day_opener.llm_router, "get_response", AsyncMock(side_effect=RuntimeError("down")))
    r = client.get("/api/conversation/opener")
    assert r.status_code == 200
    body = r.json()
    assert body["day"] == DAY and body["part"] in ("morning", "afternoon", "evening", "night")
    assert body["text"] == day_opener.FALLBACKS[body["part"]]


def test_opener_is_generated_cached_per_day_and_part(client, monkeypatch):
    mock = AsyncMock(return_value='  "How did the interview with Priya go?"  ')
    monkeypatch.setattr(day_opener.llm_router, "get_response", mock)
    first = client.get("/api/conversation/opener").json()
    second = client.get("/api/conversation/opener").json()
    assert first == second and first["text"] == "How did the interview with Priya go?"
    assert mock.await_count == 1


def test_opener_slow_model_times_out_into_fallback(client, monkeypatch):
    async def slow(**kwargs):
        await asyncio.sleep(1)
    monkeypatch.setattr(day_opener, "OPENER_TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr(day_opener.llm_router, "get_response", slow)
    body = client.get("/api/conversation/opener").json()
    assert body["text"] == day_opener.FALLBACKS[body["part"]]


def test_chat_saves_opener_first_and_sends_it_as_assistant_turn(chat, temp_db):
    seen = {}

    async def stream(*a, **k):
        seen["history"] = k["chat_history"]
        yield "Glad you told me."
    with patch("app.main.llm_router.get_response_stream", side_effect=stream), \
            patch("app.services.cognitive_analyzer.CognitiveAnalyzer.analyze_state", new=AsyncMock(return_value={})):
        chat.post("/api/chat/stream", json={"message": "It went well, thanks for asking", "session_hash": "sess-open",
                                            "opener": "Hey, how did today go?"})
        chat.post("/api/chat/stream", json={"message": "We then talked a lot", "session_hash": "sess-open",
                                            "opener": "A different opener that must be ignored"})
    rows = [(m["role"], m["content"]) for m in temp_db.get_session_history("sess-open")]
    assert rows[:3] == [("ai", "Hey, how did today go?"), ("user", "It went well, thanks for asking"), ("ai", "Glad you told me.")]
    assert all("different opener" not in c for _, c in rows)
    assert seen["history"][0]["content"] == "Hey, how did today go?"      # second turn history starts with the opener


def test_opener_first_turn_history_contains_it_and_temporary_ignores_it(chat, temp_db):
    seen = []

    async def stream(*a, **k):
        seen.append(k["chat_history"])
        yield "ok"
    with patch("app.main.llm_router.get_response_stream", side_effect=stream), \
            patch("app.services.cognitive_analyzer.CognitiveAnalyzer.analyze_state", new=AsyncMock(return_value={})):
        chat.post("/api/chat/stream", json={"message": "It went well today honestly", "session_hash": "s1", "opener": "How was today?"})
        chat.post("/api/chat/stream", json={"message": "It went well today honestly", "session_hash": "temporary", "opener": "How was today?"})
    assert [m["content"] for m in seen[0]] == ["How was today?"] and seen[0][0]["role"] in ("ai", "assistant")
    assert seen[1] == []
    assert temp_db.get_session_history("temporary") == []


def test_opener_is_length_limited(chat):
    r = chat.post("/api/chat/stream", json={"message": "hello there friend", "session_hash": "s2", "opener": "x" * 501})
    assert r.status_code == 422


# -- conversation prompt ----------------------------------------------------------
def test_base_prompt_keeps_safety_rules_and_adds_conversation_guidance():
    for must in ("never message them on your own", "Never say you will ping", "ask rather than inventing personal facts",
                 "Keep private reasoning out of the reply", "Ask at most one question"):
        assert must.lower() in BASE_PROMPT.lower()
    assert "therapist-speak" in BASE_PROMPT
    # The mentor understands the whole message, answers every question, gives insight, then leads.
    assert "ANSWER EVERYTHING THEY ASKED" in BASE_PROMPT and "GIVE INSIGHT, NOT A SUMMARY" in BASE_PROMPT
    assert "THEN LEAD" in BASE_PROMPT and "MATCH THEIR DEPTH" in BASE_PROMPT
    assert "pick one" in BASE_PROMPT and "follow up on the last step you gave" in BASE_PROMPT.lower()
    assert "=== VOLATILE CONTEXT" not in BASE_PROMPT


def test_day_context_asks_about_day_and_goals_then_stops(db):
    prompt = generate_dynamic_prompt(user_id=USER, memory_manager=db, session_hash="s")
    static, volatile = prompt.split("=== VOLATILE CONTEXT", 1)
    assert "[DAY CONVERSATION]" in volatile and "[DAY CONVERSATION]" not in static
    assert "have not yet talked about their day" in volatile and "fewer than two active goals" in volatile
    assert "Never say you created" in volatile
    db.add_user_goal(USER, "Goal one", "Personal")
    db.add_user_goal(USER, "Goal two", "Personal")
    sess = db.get_current_session(USER)["session_hash"]
    db.add_chat_message(sess, "user", "Work was exhausting today and then my sister called about the move")
    db.add_chat_message(sess, "user", "anyway what do you think")
    again = generate_dynamic_prompt(user_id=USER, memory_manager=db, session_hash=sess).split("=== VOLATILE CONTEXT", 1)[1]
    assert "already talked about their day today" in again and "fewer than two active goals" not in again


def test_model_due_date_in_the_past_moves_to_next_year_or_is_dropped():
    from datetime import date
    from app.memory.suggestions import _future_date
    today = date(2026, 11, 28)
    assert _future_date("2026-03-01", today) == "2027-03-01"   # "before March" said in November
    assert _future_date("2027-01-15", today) == "2027-01-15"
    assert _future_date("2026-11-28", today) == "2026-11-28"
    assert _future_date("2024-05-01", today) == ""             # far past: not guessable
    assert _future_date("garbage", today) == ""



def _say(db, session, role, text, created_at=None):
    import sqlite3
    from contextlib import closing
    with closing(sqlite3.connect(db.db_path)) as conn, conn:
        conn.execute("INSERT OR IGNORE INTO chat_sessions (session_hash, user_id) VALUES (?, ?)", (session, USER))
        conn.execute("INSERT INTO chat_messages (session_hash, role, content, created_at) VALUES (?, ?, ?, COALESCE(?, CURRENT_TIMESTAMP))",
                     (session, role, text, created_at))


def test_last_step_from_another_recent_chat_is_offered_for_follow_up(db):
    from app.prompts.dynamic_prompt import last_step_context
    _say(db, "old", "user", "I keep scrolling at night")
    _say(db, "old", "ai", "Tonight at 10: phone in the other room. That's it.")
    text = last_step_context(db, USER, "new")
    assert "phone in the other room" in text and "follow up" in text
    assert last_step_context(db, USER, "old") == ""          # its own chat is already in history
    assert last_step_context(db, USER, "temporary") == ""
    prompt = generate_dynamic_prompt(user_id=USER, memory_manager=db, session_hash="new", per_chat_history=[])
    assert "YOUR LAST REPLY IN ANOTHER CHAT" in prompt


def test_last_step_ignores_old_chats(db):
    from app.prompts.dynamic_prompt import last_step_context
    _say(db, "old", "ai", "Do one video tonight.", created_at="2020-01-01 10:00:00")
    assert last_step_context(db, USER, "new") == ""

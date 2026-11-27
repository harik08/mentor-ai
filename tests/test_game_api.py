"""tests/test_game_api.py — /api/game response shapes and flows (TestClient, isolated DB)."""
import pytest
from fastapi.testclient import TestClient

import app.main as app_main
from app.accountability import store, tracker

USER = 12345
DAY = "2026-11-26"


@pytest.fixture
def client(temp_db, monkeypatch):
    monkeypatch.setattr(app_main, "memory_manager", temp_db)
    monkeypatch.setattr(store, "DB_PATH", temp_db.db_path)
    monkeypatch.setattr(tracker, "accountability_day", lambda now=None: DAY)
    c = TestClient(app_main.app)
    c.db = temp_db
    return c


def test_status_shape_on_fresh_profile(client):
    r = client.get("/api/game/status")
    assert r.status_code == 200
    s = r.json()
    assert s["awakened_on"] == DAY and s["level"] == 1 and s["rank"] == "Initiate"
    assert (s["total_xp"], s["xp_into_level"], s["xp_to_next"]) == (0, 0, 100)
    assert (s["hp"], s["max_hp"]) == (100, 100)
    assert s["penalty_zone"] == {"active": False, "since": None, "recovery_progress": 0, "recovery_goal": 3}
    assert [x["key"] for x in s["stats"]] == ["str", "vit", "int", "wil", "wlt", "cha"]
    assert set(s["stats"][0]) == {"key", "name", "level", "xp", "xp_into_level", "xp_to_next"}
    assert s["today"] == {"day": DAY, "xp_gained": 0, "hp_change": 0, "quests_due": 0,
                          "quests_done": 0, "daily_clear": False}
    assert s["pending_level_ups"] == [] and s["new_titles"] == [] and s["titles"] == []
    assert s["mentor_game_voice"] is True


def test_quests_shape_and_completion_flow(client):
    c1 = store.create_commitment(USER, "Gym", priority=1, time_of_day="07:00", start_date="2026-11-01")
    store.create_commitment(USER, "Read", start_date="2026-11-01")
    gid = client.db.add_user_goal(USER, "Ship v2", "Career", due_date="2026-12-20")
    q = client.get("/api/game/quests").json()
    assert q["day"] == DAY and len(q["daily"]) == 2
    gym = q["daily"][0]
    assert gym["title"] == "Gym" and gym["stat"] == "str" and gym["status"] == "pending"
    assert gym["xp_reward"] == 15 and gym["xp_penalty"] == 8 and gym["hp_penalty"] == 8
    assert set(gym) >= {"instance_id", "commitment_id", "title", "kind", "stat", "xp_reward",
                        "hp_penalty", "xp_penalty", "status", "due_time", "streak"}
    assert q["bosses"] == [{"goal_id": gid, "title": "Ship v2", "stat": "wlt", "progress": 0,
                            "due_date": "2026-12-20", "xp_reward": 150}]
    assert q["weekly_boss"] == {"week": "2026-W48", "done": 0, "due": 2, "target_pct": 80,
                                "xp_reward": 100, "defeated": False}
    assert q["recovery_quest"] is None

    r = client.post(f"/api/tracker/instances/{gym['instance_id']}/status", json={"status": "done"})
    assert r.status_code == 200
    s = client.get("/api/game/status").json()
    assert s["total_xp"] == 15 and s["today"]["quests_done"] == 1 and s["today"]["quests_due"] == 2
    assert [t["key"] for t in s["new_titles"]] == ["first_quest"]
    log = client.get("/api/game/log?limit=10").json()
    assert log[0]["reason"] == "Completed: Gym" and log[0]["xp_delta"] == 15 and log[0]["stat"] == "str"
    assert set(log[0]) == {"id", "at", "game_day", "reason", "source_type", "stat", "xp_delta", "hp_delta"}
    assert c1 > 0


def test_breakdown_endpoints(client):
    r = client.post("/api/game/breakdowns", json={"note": "bad day", "intensity": 2})
    assert r.status_code == 200
    body = r.json()
    assert body["breakdown"]["status"] == "active" and body["breakdown"]["source"] == "user"
    assert body["status"]["hp"] == 85 and body["status"]["total_xp"] == 10
    bid = body["breakdown"]["id"]
    lst = client.get("/api/game/breakdowns?days=30").json()
    assert [b["id"] for b in lst] == [bid]
    d = client.delete(f"/api/game/breakdowns/{bid}")
    assert d.status_code == 200 and d.json()["breakdown"]["status"] == "dismissed"
    assert d.json()["status"]["hp"] == 100 and d.json()["status"]["total_xp"] == 0
    assert client.delete("/api/game/breakdowns/9999").status_code == 404
    assert client.post("/api/game/breakdowns", json={"intensity": 7}).status_code == 422


def test_ack_and_preferences(client):
    client.get("/api/game/status")
    assert client.post("/api/game/preferences", json={"mentor_game_voice": False}).json()["mentor_game_voice"] is False
    assert client.post("/api/game/ack", json={"level": 1, "titles": []}).status_code == 200
    g = client.db.add_user_goal(USER, "Boss", "Career")
    client.db.update_user_goal(g, progress=100.0, status="completed")      # 240 xp -> level 2
    s = client.get("/api/game/status").json()
    assert s["level"] == 2 and s["pending_level_ups"][0]["level"] == 2
    assert s["pending_level_ups"][0]["rank"] == "Initiate"
    keys = [t["key"] for t in s["new_titles"]]
    s2 = client.post("/api/game/ack", json={"level": 2, "titles": keys}).json()
    assert s2["pending_level_ups"] == [] and s2["new_titles"] == [] and len(s2["titles"]) == len(keys)


def test_side_quest_endpoints(client):
    r = client.post("/api/game/side-quests", json={"title": "Helped a friend move", "stat": "cha"})
    assert r.status_code == 200
    q = r.json()
    assert q["status"] == "pending" and q["stat"] == "cha"
    assert client.get("/api/game/status").json()["total_xp"] == 0
    pending = client.get("/api/game/side-quests?status=pending").json()
    assert [p["xp"] for p in pending] == [8]          # the card shows the reward
    c = client.post(f"/api/game/side-quests/{q['id']}/confirm")
    assert c.status_code == 200
    assert c.json()["side_quest"]["status"] == "confirmed" and c.json()["status"]["total_xp"] == 8
    q2 = client.post("/api/game/side-quests", json={"title": "Nope"}).json()
    assert client.delete(f"/api/game/side-quests/{q2['id']}").status_code == 200
    assert client.post(f"/api/game/side-quests/{q2['id']}/confirm").status_code == 409
    assert client.post("/api/game/side-quests/9999/confirm").status_code == 404
    assert client.delete("/api/game/side-quests/9999").status_code == 404
    assert client.post("/api/game/side-quests", json={"title": "x", "stat": "bogus"}).status_code == 422
    assert client.get("/api/game/side-quests").json() == []


@pytest.mark.auth
def test_endpoints_require_owner_login(temp_db, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", temp_db.db_path)
    unauth = TestClient(app_main.app)
    assert unauth.get("/api/game/status").status_code in (401, 403)

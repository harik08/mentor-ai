"""tests/test_game_sync.py — ledger sync from tracker/goal events, breakdowns, side quests."""
import sqlite3
from datetime import date, datetime, timedelta

import pytest

from app.accountability import store, tracker
from app.game import config as C
from app.game import ledger, service, sync

USER = 12345
DAY = "2026-11-26"          # a Thursday


@pytest.fixture
def db(temp_db, monkeypatch):
    """Isolated DB with a controllable accountability day."""
    state = {"day": DAY}
    monkeypatch.setattr(store, "DB_PATH", temp_db.db_path)
    monkeypatch.setattr(tracker, "accountability_day", lambda now=None: state["day"])
    temp_db.state = state
    return temp_db


def commit(db, title="Gym", kind="habit", priority=2, **kw):
    return store.create_commitment(USER, title, kind=kind, priority=priority, start_date="2026-11-01",
                                   db_path=db.db_path, **kw)


def inst(db, cid, day=DAY):
    return store.upsert_instance(cid, USER, day, "", db_path=db.db_path)


def mark(db, iid, status="done", **kw):
    return tracker.record_status(iid, status, recorded_by="user", db_path=db.db_path, **kw)


def keys(db):
    return {r["dedupe_key"]: r for r in ledger.list_rows(USER, db.db_path)}


def test_profile_created_lazily_on_current_day(db):
    assert ledger.get_profile(USER, db.db_path) is None
    prof = sync.ensure_profile(USER, db.db_path)
    assert prof["awakened_on"] == DAY and prof["last_seen_level"] == 1 and prof["mentor_game_voice"] == 1


def test_done_instance_awards_xp_and_hp(db):
    i = inst(db, commit(db, "Gym", priority=1))
    mark(db, i)
    row = keys(db)[f"inst:{i}"]
    assert row["xp_delta"] == 15            # 10 * 1.5 (priority 1) * (1 + 1/60) = 15.25
    assert row["hp_delta"] == 2
    assert row["stat"] == "str" and row["game_day"] == DAY


def test_done_xp_by_kind_and_priority(db):
    h = inst(db, commit(db, "Plain habit", priority=3))
    t = inst(db, commit(db, "Do taxes", kind="task", priority=1))
    d = inst(db, commit(db, "Mentor task", kind="directive", priority=2))
    for i in (h, t, d):
        mark(db, i)
    k = keys(db)
    assert k[f"inst:{h}"]["xp_delta"] == 7      # 10 * 0.7 * (1 + 1/60)
    assert k[f"inst:{t}"]["xp_delta"] == 23     # 15 * 1.5 = 22.5, half up
    assert k[f"inst:{d}"]["xp_delta"] == 20


def test_vitality_done_gives_extra_hp(db):
    i = inst(db, commit(db, "Sleep by 11"))
    mark(db, i)
    assert keys(db)[f"inst:{i}"]["hp_delta"] == C.DONE_HP_VITALITY


def test_missed_then_corrected_to_done_replaces_row(db):
    i = inst(db, commit(db, "Read"))
    mark(db, i, "missed")
    k = keys(db)[f"inst:{i}"]
    assert (k["xp_delta"], k["hp_delta"]) == (-5, -8)
    mark(db, i, "done")
    rows = [r for r in ledger.list_rows(USER, db.db_path) if r["dedupe_key"] == f"inst:{i}"]
    assert len(rows) == 1 and rows[0]["xp_delta"] > 0                # replaced, not stacked
    st = service.get_status(USER, db.db_path, today=DAY)
    assert st["total_xp"] == rows[0]["xp_delta"]
    mark(db, i, "pending")
    assert f"inst:{i}" not in keys(db)


def test_done_to_missed_to_done_does_not_stack(db):
    i = inst(db, commit(db, "Read"))
    for status in ("done", "missed", "done", "done"):
        mark(db, i, status)
    assert sum(1 for key in keys(db) if key == f"inst:{i}") == 1
    assert service.get_status(USER, db.db_path, today=DAY)["total_xp"] == keys(db)[f"inst:{i}"]["xp_delta"]


def test_skip_is_free(db):
    i = inst(db, commit(db, "Run"))
    mark(db, i, "skipped", skip_confirmed=True, skip_reason="rest day")
    assert f"inst:{i}" not in keys(db)
    st = service.get_status(USER, db.db_path, today=DAY)
    assert st["total_xp"] == 0 and st["hp"] == 100


def test_expired_notified_is_missed_unnotified_is_free(db):
    sync.ensure_profile(USER, db.db_path)
    notified = inst(db, commit(db, "Walk"))
    silent = inst(db, commit(db, "Stretch"))
    with sqlite3.connect(db.db_path) as conn:
        conn.execute("UPDATE commitment_instances SET notified_at='2026-11-26T09:00:00' WHERE id=?", (notified,))
    db.state["day"] = "2026-11-28"                 # rollover has passed
    tracker.close_expired_instances(USER, datetime(2026, 11, 28, 9, 0), db_path=db.db_path)
    k = keys(db)
    assert k[f"inst:{notified}"]["xp_delta"] == -5
    assert f"inst:{silent}" not in k                 # 'unknown': the user was never reached


def test_awakening_day_cutoff(db):
    sync.ensure_profile(USER, db.db_path)            # awakened 2026-11-26
    c = commit(db, "Old habit")
    before, on = inst(db, c, "2026-11-25"), inst(db, c, "2026-11-26")
    mark(db, before)
    mark(db, on)
    k = keys(db)
    assert f"inst:{before}" not in k and f"inst:{on}" in k


def test_daily_clear_requires_two_due_and_all_done(db):
    a, b = inst(db, commit(db, "A")), inst(db, commit(db, "B"))
    mark(db, a)
    assert f"clear:{DAY}" not in keys(db)
    mark(db, b)
    row = keys(db)[f"clear:{DAY}"]
    assert (row["xp_delta"], row["hp_delta"]) == (25, 10)
    mark(db, b, "pending")
    assert f"clear:{DAY}" not in keys(db)
    solo = inst(db, commit(db, "C"), "2026-11-27")   # a single due instance never clears
    mark(db, solo)
    assert "clear:2026-11-27" not in keys(db)


def test_skip_does_not_block_daily_clear(db):
    a, b, c = (inst(db, commit(db, t)) for t in ("A", "B", "C"))
    mark(db, a)
    mark(db, b)
    mark(db, c, "skipped", skip_confirmed=True, skip_reason="rest day")
    assert f"clear:{DAY}" in keys(db)


def test_streak_bonus_and_streak_break(db):
    sync.ensure_profile(USER, db.db_path)
    c = commit(db, "Meditate")
    start = date(2026, 11, 26)
    ids = [inst(db, c, (start + timedelta(days=n)).isoformat()) for n in range(8)]
    for iid in ids[:7]:
        mark(db, iid)
    k = keys(db)
    assert k[f"inst:{ids[6]}"]["meta"]["streak"] == 7
    assert k[f"inst:{ids[6]}"]["xp_delta"] > k[f"inst:{ids[0]}"]["xp_delta"]    # streak bonus grows
    mark(db, ids[7], "missed")
    k = keys(db)
    assert k[f"inst:{ids[7]}"]["xp_delta"] == -5
    assert k[f"streak_break:{c}:{(start + timedelta(days=7)).isoformat()}"]["hp_delta"] == -5
    mark(db, ids[7], "done")
    assert not any(key.startswith("streak_break") for key in keys(db))


def test_goal_milestones_boss_and_baseline(db):
    old_goal = db.add_user_goal(USER, "Old goal", "Career", progress=60.0)
    done_goal = db.add_user_goal(USER, "Already won", "Career", progress=100.0)
    db.update_user_goal(done_goal, status="completed")
    sync.ensure_profile(USER, db.db_path)          # baseline: 25/50 of old goal, whole done goal
    g = db.add_user_goal(USER, "Ship v2", "Career")
    db.update_user_goal(old_goal, progress=80.0)
    k = keys(db)
    assert k[f"goal_ms:{old_goal}:25"]["xp_delta"] == 0 and k[f"goal_ms:{old_goal}:50"]["xp_delta"] == 0
    assert k[f"goal_ms:{old_goal}:75"]["xp_delta"] == 30
    db.update_user_goal(done_goal, progress=100.0)
    assert k[f"goal_done:{done_goal}"]["xp_delta"] == 0
    assert "boss_slayer" not in {t["title_key"] for t in ledger.list_titles(USER, db.db_path)}

    db.update_user_goal(g, progress=30.0)
    db.update_user_goal(g, progress=55.0)
    k = keys(db)
    assert k[f"goal_ms:{g}:25"]["xp_delta"] == 30 and k[f"goal_ms:{g}:50"]["xp_delta"] == 30
    assert f"goal_ms:{g}:75" not in k and f"goal_done:{g}" not in k
    db.update_user_goal(g, progress=100.0, status="completed")
    db.update_user_goal(g, progress=100.0)         # repeating the update never stacks
    k = keys(db)
    assert k[f"goal_done:{g}"]["xp_delta"] == 150 and k[f"goal_ms:{g}:75"]["xp_delta"] == 30
    assert k[f"goal_done:{g}"]["stat"] == "wlt"
    assert sum(1 for key in k if key.startswith(f"goal_ms:{g}:")) == 3
    assert "boss_slayer" in {t["title_key"] for t in ledger.list_titles(USER, db.db_path)}


def test_overdue_task_once_and_not_when_done_in_time(db):
    sync.ensure_profile(USER, db.db_path)
    late = commit(db, "File report", kind="task", deadline_date="2026-11-27")
    ok = commit(db, "Pay bill", kind="task", deadline_date="2026-11-27")
    mark(db, inst(db, ok, "2026-11-26"))
    sync.daily_tick(USER, "2026-11-29", db.db_path)
    sync.daily_tick(USER, "2026-11-30", db.db_path)       # idempotent: still one row
    k = keys(db)
    assert k[f"overdue:{late}"]["xp_delta"] == -10 and k[f"overdue:{late}"]["hp_delta"] == -10
    assert f"overdue:{ok}" not in k
    assert sum(1 for key in k if key.startswith("overdue:")) == 1


def test_daily_tick_regen_is_idempotent_and_starts_at_awakening(db):
    sync.ensure_profile(USER, db.db_path)
    sync.daily_tick(USER, "2026-11-27", db.db_path)
    sync.daily_tick(USER, "2026-11-27", db.db_path)
    k = keys(db)
    assert k["regen:2026-11-27"]["hp_delta"] == 10
    assert "regen:2026-11-25" not in k and sum(1 for key in k if key.startswith("regen:")) == 2


def test_idle_penalty_is_capped_per_gap(db):
    sync.ensure_profile(USER, db.db_path)           # awakened 11-26, never any chat
    day = date(2026, 11, 27)
    while day <= date(2026, 12, 10):
        sync.daily_tick(USER, day.isoformat(), db.db_path)
        day += timedelta(days=1)
    idle = sorted(key for key in keys(db) if key.startswith("idle:"))
    assert idle == ["idle:2026-11-30", "idle:2026-12-01", "idle:2026-12-02"]
    assert all(keys(db)[key]["hp_delta"] == -5 for key in idle)


def test_weekly_boss(db):
    db.state["day"] = "2026-11-23"                  # Monday of ISO week 48
    sync.ensure_profile(USER, db.db_path)
    c = commit(db, "Daily")
    ids = [inst(db, c, (date(2026, 11, 23) + timedelta(days=n)).isoformat()) for n in range(7)]
    db.state["day"] = "2026-11-30"                  # the week is over
    for iid in ids[:5]:                             # 5/7 = 71%
        mark(db, iid)
    sync.daily_tick(USER, "2026-11-30", db.db_path)
    assert "weekly:2026-W48" not in keys(db)
    mark(db, ids[5])                                # 6/7 = 86%
    assert keys(db)["weekly:2026-W48"]["xp_delta"] == 100


def test_breakdown_costs_hp_gives_xp_and_dismiss_reverses(db):
    b = service.log_breakdown(USER, "user", 2, "rough day", db_path=db.db_path, today=DAY)
    row = keys(db)[f"breakdown:{b['id']}"]
    assert (row["xp_delta"], row["hp_delta"], row["stat"]) == (10, -15, "wil")
    st = service.get_status(USER, db.db_path, today=DAY)
    assert st["hp"] == 85 and st["total_xp"] == 10
    assert "honest_voice" in {t["key"] for t in st["titles"]}
    # mentor detection: none when a breakdown is already active that day
    assert service.log_breakdown(USER, "mentor", 3, "", db_path=db.db_path, today=DAY) is None
    assert service.dismiss_breakdown(USER, b["id"], db.db_path)["status"] == "dismissed"
    st = service.get_status(USER, db.db_path, today=DAY)
    assert st["hp"] == 100 and st["total_xp"] == 0
    assert f"breakdown:{b['id']}" not in keys(db)
    m = service.log_breakdown(USER, "mentor", 3, "panic", db_path=db.db_path, today=DAY)
    assert m is not None and m["source"] == "mentor"


def test_side_quest_flow_and_daily_cap(db):
    q = service.create_side_quest(USER, "Helped a neighbour", db_path=db.db_path, today=DAY)
    assert q["status"] == "pending" and q["stat"] == "wil"
    assert f"side:{q['id']}" not in keys(db)         # nothing counts until confirmed
    service.confirm_side_quest(USER, q["id"], db.db_path, today=DAY)
    assert keys(db)[f"side:{q['id']}"]["xp_delta"] == 8
    service.confirm_side_quest(USER, q["id"], db.db_path, today=DAY)   # idempotent
    for n in range(4):
        x = service.create_side_quest(USER, f"Deed {n}", "cha", db.db_path, today=DAY)
        service.confirm_side_quest(USER, x["id"], db.db_path, today=DAY)
    extra = service.create_side_quest(USER, "One too many", db_path=db.db_path, today=DAY)
    with pytest.raises(service.GameError) as err:
        service.confirm_side_quest(USER, extra["id"], db.db_path, today=DAY)
    assert err.value.code == 409
    assert service.reject_side_quest(USER, extra["id"], db.db_path)
    assert service.list_side_quests(USER, "pending", db.db_path) == []


def test_level_up_notice_ack_and_titles(db):
    i = inst(db, commit(db, "Hard thing", kind="directive", priority=1))
    mark(db, i)
    g = db.add_user_goal(USER, "Boss goal", "Career")
    db.update_user_goal(g, progress=100.0, status="completed")
    st = service.get_status(USER, db.db_path, today=DAY)
    assert st["level"] == 2 and st["rank"] == "Initiate"
    assert [lu["level"] for lu in st["pending_level_ups"]] == [2]
    new = [t["key"] for t in st["new_titles"]]
    assert "first_quest" in new and "boss_slayer" in new
    st2 = service.ack(USER, level=st["level"], titles=new, db_path=db.db_path)
    assert st2["pending_level_ups"] == [] and st2["new_titles"] == []
    assert len(st2["titles"]) == len(st["titles"])


def test_prompt_summary_respects_voice_preference(db):
    line = service.prompt_summary(USER, db.db_path)
    assert line.startswith("GAME: Lv 1 Initiate | HP 100/100")
    service.set_preferences(USER, mentor_game_voice=False, db_path=db.db_path)
    assert service.prompt_summary(USER, db.db_path) == ""
    assert service.prompt_summary(USER, db.db_path, force=True) != ""


def test_game_failure_never_breaks_tracking(db, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("game exploded")
    monkeypatch.setattr(sync, "sync_instance", boom)
    i = inst(db, commit(db, "Gym"))
    assert mark(db, i)["status"] == "done"


def test_penalty_zone_end_to_end(db):
    sync.ensure_profile(USER, db.db_path)
    for n in range(7):                                  # 7 x -15 HP breakdowns: HP 100 -> 0
        service.log_breakdown(USER, "user", 3, "", db.db_path, today=DAY)
    st = service.get_status(USER, db.db_path, today=DAY)
    assert st["hp"] == 0 and st["penalty_zone"]["active"] and st["penalty_zone"]["since"] == DAY
    ids = [inst(db, commit(db, f"Quest {n}"), "2026-11-27") for n in range(3)]
    db.state["day"] = "2026-11-27"
    for n, iid in enumerate(ids, 1):
        mark(db, iid)
        st = service.get_status(USER, db.db_path, today="2026-11-27")
        assert st["penalty_zone"]["recovery_progress"] == (n if n < 3 else 0)
    # HP set to 50% of max (level 2 by now: 105 -> 52), then the daily clear adds +10
    assert not st["penalty_zone"]["active"] and st["hp"] == C.max_hp(st["level"]) * 50 // 100 + 10
    assert "risen" in {t["key"] for t in st["titles"]}
    log = service.get_log(USER, 5, db.db_path)
    assert any(e["source_type"] == "recovery" and e["xp_delta"] == 40 for e in log)

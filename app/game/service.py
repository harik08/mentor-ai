"""
app/game/service.py — read model and actions of the leveling system.

Functions the mentor integration can call (all take user_id, optional db_path):
  get_status(user_id) -> dict            prompt_summary(user_id) -> str ("" when game voice is off)
  log_breakdown(user_id, source, intensity, note) -> dict | None
  create_side_quest(user_id, title, stat=None) -> dict
  confirm_side_quest(user_id, quest_id) -> dict      reject_side_quest(user_id, quest_id) -> bool
"""
from contextlib import closing
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from app.accountability import tracker
from app.game import config as C
from app.game import ledger, sync
from app.game.replay import ReplayResult, replay
from app.game.stats import classify_stat
from app.utils.logger import get_logger

logger = get_logger(__name__)

VALID_SOURCES = ("user", "mentor")


class GameError(Exception):
    """A rule of the game refused the action (carries an HTTP-ish code)."""

    def __init__(self, message: str, code: int = 400):
        super().__init__(message)
        self.code = code


def _today(today: Optional[str] = None) -> str:
    return today or tracker.accountability_day()


def _state(user_id: int, db_path: Optional[str]):
    prof = sync.ensure_profile(user_id, db_path)
    result = replay(ledger.list_rows(user_id, db_path), prof.get("peak_level") or 1)
    if result.level > (prof.get("peak_level") or 1):
        ledger.update_profile(user_id, db_path, peak_level=result.level)
        prof["peak_level"] = result.level
    return prof, result


def _iso_week(d: date) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


# ── status ──────────────────────────────────────────────────────────────
def _stat_rows(result: ReplayResult) -> List[Dict[str, Any]]:
    out = []
    for key in C.STAT_ORDER:
        xp = result.stats.get(key, 0)
        lvl = C.stat_level_for_xp(xp)
        start = C.stat_level_start(lvl)
        out.append({"key": key, "name": C.STAT_NAMES[key], "level": lvl, "xp": xp,
                    "xp_into_level": xp - start,
                    "xp_to_next": C.stat_level_start(lvl + 1) - start})
    return out


def _today_counts(user_id: int, day: str, db_path: Optional[str]) -> Dict[str, int]:
    with closing(ledger.connect(db_path)) as conn:
        rows = conn.execute("SELECT status FROM commitment_instances WHERE user_id=? AND due_date=?",
                            (user_id, day)).fetchall()
    rows = [r for r in rows if r["status"] != "skipped"]   # a skip is rest, not a quest left
    return {"due": len(rows), "done": sum(1 for r in rows if r["status"] == "done")}


def get_status(user_id: int, db_path: Optional[str] = None, today: Optional[str] = None) -> Dict[str, Any]:
    prof, r = _state(user_id, db_path)
    day = _today(today)
    counts = _today_counts(user_id, day, db_path)
    titles = [{"key": t["title_key"], "name": C.TITLES.get(t["title_key"], t["title_key"]),
               "earned_at": t["earned_at"], "acked": bool(t.get("acked"))}
              for t in ledger.list_titles(user_id, db_path)]
    last_seen = prof.get("last_seen_level") or 1
    return {
        "awakened_on": prof["awakened_on"],
        "level": r.level,
        "rank": C.rank_for_level(r.level),
        "total_xp": r.total_xp,
        "xp_into_level": r.xp_into_level,
        "xp_to_next": r.xp_to_next,
        "hp": r.hp,
        "max_hp": r.max_hp,
        "penalty_zone": {"active": r.zone_active, "since": r.zone_since,
                         "recovery_progress": r.recovery_progress if r.zone_active else 0,
                         "recovery_goal": C.RECOVERY_INSTANCES},
        "stats": _stat_rows(r),
        "today": {
            "day": day,
            "xp_gained": r.day_xp.get(day, 0),
            "hp_change": r.day_hp.get(day, 0),
            "quests_due": counts["due"],
            "quests_done": counts["done"],
            "daily_clear": ledger.get_row(user_id, f"clear:{day}", db_path) is not None,
        },
        "pending_level_ups": [
            {"level": lu["level"], "rank": C.rank_for_level(lu["level"]), "at": lu["at"]}
            for lu in r.level_ups if lu["level"] > last_seen],
        "new_titles": [{k: v for k, v in t.items() if k != "acked"} for t in titles if not t["acked"]],
        "titles": [{k: v for k, v in t.items() if k != "acked"} for t in titles],
        "mentor_game_voice": bool(prof.get("mentor_game_voice", 1)),
    }


# ── quests ──────────────────────────────────────────────────────────────
def get_quests(user_id: int, db_path: Optional[str] = None, today: Optional[str] = None) -> Dict[str, Any]:
    prof, r = _state(user_id, db_path)
    day = _today(today)
    try:
        tracker.materialize_day(user_id, day, db_path=db_path)
    except Exception as e:
        logger.warning(f"game: could not materialize {day}: {e}")
    daily: List[Dict[str, Any]] = []
    with closing(ledger.connect(db_path)) as conn:
        insts = [dict(x) for x in conn.execute(
            """SELECT i.*, c.title, c.kind, c.priority, c.description, c.goal_id, c.id AS cid
               FROM commitment_instances i JOIN commitments c ON c.id = i.commitment_id
               WHERE i.user_id=? AND i.due_date=? ORDER BY c.priority, i.due_time, i.id""", (user_id, day))]
        for it in insts:
            comm = {"id": it["cid"], "title": it["title"], "kind": it["kind"], "priority": it["priority"],
                    "description": it["description"], "goal_id": it["goal_id"]}
            stat = sync._stat_for_commitment(conn, comm)
            history = [dict(x) for x in conn.execute(
                "SELECT id, due_date, status FROM commitment_instances WHERE commitment_id=?", (it["cid"],))]
            streak = sync._streak_timeline(history)[it["id"]]
            after = streak["after"] if it["status"] == "done" else streak["before"] + 1
            reward = sync.instance_effect(it["kind"], "done", it["priority"], after, stat) or {"xp": 0}
            w = C.priority_weight(it["priority"])
            if it["kind"] == "task":
                xp_pen, hp_pen = C.round_half_up(C.OVERDUE_XP * w), C.OVERDUE_HP
            else:
                xp_pen, hp_pen = C.round_half_up(C.MISSED_XP * w), C.MISSED_HP
            daily.append({
                "instance_id": it["id"], "commitment_id": it["cid"], "title": it["title"],
                "kind": it["kind"], "stat": stat, "xp_reward": reward["xp"], "hp_penalty": hp_pen,
                "xp_penalty": xp_pen, "status": it["status"], "due_time": it.get("due_time") or "",
                "streak": streak["before"] if it["status"] != "done" else streak["after"],
            })
        goals = [dict(x) for x in conn.execute(
            "SELECT * FROM user_goals WHERE user_id=? AND status='active' AND COALESCE(archived,0)=0 "
            "ORDER BY due_date IS NULL, due_date, id", (user_id,))]
    bosses = []
    for g in goals:
        pct = sync._goal_pct(g)
        if sync._goal_is_done(g, pct):
            continue
        bosses.append({"goal_id": g["id"], "title": g["title"],
                       "stat": classify_stat(g.get("category"), g.get("title")),
                       "progress": int(pct), "due_date": g.get("due_date") or None,
                       "xp_reward": C.GOAL_DONE_XP})

    wk_start = sync._week_start(date.fromisoformat(day))
    first = max(wk_start.isoformat(), prof["awakened_on"])
    with closing(ledger.connect(db_path)) as conn:
        wrows = conn.execute(
            "SELECT status FROM commitment_instances WHERE user_id=? AND due_date>=? AND due_date<=?",
            (user_id, first, (wk_start + timedelta(days=6)).isoformat())).fetchall()
    week = _iso_week(wk_start)
    weekly = {"week": week, "done": sum(1 for x in wrows if x["status"] == "done"), "due": len(wrows),
              "target_pct": C.WEEKLY_BOSS_PCT, "xp_reward": C.WEEKLY_BOSS_XP,
              "defeated": ledger.get_row(user_id, f"weekly:{week}", db_path) is not None}
    recovery = None
    if r.zone_active:
        recovery = {"progress": r.recovery_progress, "goal": C.RECOVERY_INSTANCES,
                    "xp_reward": C.RECOVERY_XP, "hp_restore_pct": C.RECOVERY_HP_PCT, "since": r.zone_since}
    return {"day": day, "daily": daily, "bosses": bosses, "weekly_boss": weekly, "recovery_quest": recovery,
            "side_quests": list_side_quests(user_id, "pending", db_path)}


# ── log ─────────────────────────────────────────────────────────────────
def get_log(user_id: int, limit: int = 50, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    _prof, r = _state(user_id, db_path)
    out = []
    for e in reversed(r.entries):
        if not e["xp_delta"] and not e["hp_delta"]:
            continue
        out.append({"id": e["id"], "at": e["at"], "game_day": e["game_day"], "reason": e["reason"],
                    "source_type": e["source_type"], "stat": e["stat"],
                    "xp_delta": e["xp_delta"], "hp_delta": e["hp_delta"]})
        if len(out) >= max(1, limit):
            break
    return out


# ── breakdowns ──────────────────────────────────────────────────────────
def log_breakdown(user_id: int, source: str = "user", intensity: int = 2, note: str = "",
                  db_path: Optional[str] = None, today: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """
    Records an honest bad day: -15 HP, +10 XP (Will). source='mentor' (auto-detected) is limited
    to one per day and none when any breakdown is already active that day; returns None then.
    """
    if source not in VALID_SOURCES:
        raise GameError(f"source must be one of {VALID_SOURCES}")
    intensity = max(1, min(3, int(intensity or 2)))
    sync.ensure_profile(user_id, db_path)
    day = _today(today)
    if source == "mentor" and ledger.list_breakdowns(user_id, status="active", game_day=day, db_path=db_path):
        return None
    bid = ledger.insert_breakdown(user_id, day, source, intensity, (note or "").strip(), db_path)
    ledger.upsert(user_id, f"breakdown:{bid}", day, "breakdown", C.BREAKDOWN_XP, -C.BREAKDOWN_HP,
                  "Breakdown talked through" if source == "mentor" else "Breakdown logged",
                  stat="wil", source_id=bid, meta={"intensity": intensity, "source": source}, db_path=db_path)
    sync.evaluate_titles(user_id, db_path)
    return ledger.get_breakdown(user_id, bid, db_path)


def dismiss_breakdown(user_id: int, breakdown_id: int, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """'Not a breakdown': marks it dismissed and removes its ledger row (HP and XP reverse)."""
    b = ledger.get_breakdown(user_id, breakdown_id, db_path)
    if not b:
        return None
    ledger.set_breakdown_status(user_id, breakdown_id, "dismissed", db_path)
    ledger.delete(user_id, f"breakdown:{breakdown_id}", db_path)
    return ledger.get_breakdown(user_id, breakdown_id, db_path)


def list_breakdowns(user_id: int, days: int = 30, db_path: Optional[str] = None,
                    today: Optional[str] = None) -> List[Dict[str, Any]]:
    since = (date.fromisoformat(_today(today)) - timedelta(days=max(0, days))).isoformat()
    return ledger.list_breakdowns(user_id, since_day=since, db_path=db_path)


# ── side quests ─────────────────────────────────────────────────────────
def create_side_quest(user_id: int, title: str, stat: Optional[str] = None, db_path: Optional[str] = None,
                      today: Optional[str] = None) -> Dict[str, Any]:
    """Proposes a side quest (pending). It scores nothing until the user confirms it."""
    title = (title or "").strip()
    if not title:
        raise GameError("A side quest needs a title.", 422)
    if stat is not None and stat not in C.STAT_ORDER:
        raise GameError(f"stat must be one of {C.STAT_ORDER}", 422)
    sync.ensure_profile(user_id, db_path)
    qid = ledger.insert_side_quest(user_id, _today(today), title[:200], stat or classify_stat(None, title),
                                   db_path)
    return ledger.get_side_quest(user_id, qid, db_path)


def confirm_side_quest(user_id: int, quest_id: int, db_path: Optional[str] = None,
                       today: Optional[str] = None) -> Dict[str, Any]:
    q = ledger.get_side_quest(user_id, quest_id, db_path)
    if not q:
        raise GameError("Side quest not found.", 404)
    if q["status"] == "confirmed":
        return q                                   # idempotent
    if q["status"] != "pending":
        raise GameError("This side quest was already rejected.", 409)
    day = _today(today)
    if ledger.count_confirmed_side_quests(user_id, day, db_path) >= C.SIDE_QUEST_MAX_PER_DAY:
        raise GameError(f"At most {C.SIDE_QUEST_MAX_PER_DAY} side quests count per day.", 409)
    ledger.set_side_quest_status(user_id, quest_id, "confirmed", day, db_path)
    ledger.upsert(user_id, f"side:{quest_id}", day, "side_quest", C.SIDE_QUEST_XP, 0,
                  f"Side quest: {q['title']}", stat=q["stat"], source_id=quest_id, db_path=db_path)
    sync.evaluate_titles(user_id, db_path)
    return ledger.get_side_quest(user_id, quest_id, db_path)


def reject_side_quest(user_id: int, quest_id: int, db_path: Optional[str] = None) -> bool:
    q = ledger.get_side_quest(user_id, quest_id, db_path)
    if not q:
        return False
    if q["status"] == "confirmed":
        ledger.delete(user_id, f"side:{quest_id}", db_path)
    ledger.set_side_quest_status(user_id, quest_id, "rejected", None, db_path)
    return True


def list_side_quests(user_id: int, status: Optional[str] = "pending", db_path: Optional[str] = None):
    return [{**q, "xp": C.SIDE_QUEST_XP} for q in ledger.list_side_quests(user_id, status, db_path)]


# ── ack / preferences ───────────────────────────────────────────────────
def ack(user_id: int, level: Optional[int] = None, titles: Optional[List[str]] = None,
        db_path: Optional[str] = None) -> Dict[str, Any]:
    prof, r = _state(user_id, db_path)
    if level is not None:
        ledger.update_profile(user_id, db_path,
                              last_seen_level=max(prof.get("last_seen_level") or 1, min(int(level), r.level)))
    ledger.ack_titles(user_id, titles or [], db_path)
    return get_status(user_id, db_path)


def set_preferences(user_id: int, mentor_game_voice: Optional[bool] = None,
                    db_path: Optional[str] = None) -> Dict[str, Any]:
    sync.ensure_profile(user_id, db_path)
    if mentor_game_voice is not None:
        ledger.update_profile(user_id, db_path, mentor_game_voice=1 if mentor_game_voice else 0)
    return get_status(user_id, db_path)


# ── mentor prompt ───────────────────────────────────────────────────────
def prompt_summary(user_id: int, db_path: Optional[str] = None, force: bool = False) -> str:
    """
    One compact line for the system prompt, e.g.
    'GAME: Lv 3 Initiate | HP 74/110 | XP 129/520 | penalty zone: no | quests left today: 2 | weakest stat: Charisma Lv1'
    Returns '' when mentor_game_voice is off (unless force) or on any failure.
    """
    try:
        s = get_status(user_id, db_path)
        if not s["mentor_game_voice"] and not force:
            return ""
        t = s["today"]
        weakest = min(s["stats"], key=lambda x: (x["level"], x["xp"], C.STAT_ORDER.index(x["key"])))
        zone = "ACTIVE" if s["penalty_zone"]["active"] else "no"
        return (f"GAME: Lv {s['level']} {s['rank']} | HP {s['hp']}/{s['max_hp']} | "
                f"XP {s['xp_into_level']}/{s['xp_to_next']} | penalty zone: {zone} | "
                f"quests left today: {max(0, t['quests_due'] - t['quests_done'])} | "
                f"weakest stat: {weakest['name']} Lv{weakest['level']}")
    except Exception as e:
        logger.warning(f"game: prompt summary failed: {e}")
        return ""


def milestones_since(user_id: int, since: Optional[str], db_path: Optional[str] = None) -> str:
    """
    Short note about level-ups / new titles that happened after `since` (ISO timestamp), for the
    mentor prompt. '' when nothing happened, `since` is empty/invalid, or on any failure.
    """
    if not since:
        return ""
    try:
        from datetime import timezone
        from app.utils.tz import parse_timestamp
        cutoff = parse_timestamp(since, naive_timezone=timezone.utc)
        _prof, r = _state(user_id, db_path)
        levels = [lu["level"] for lu in r.level_ups if parse_timestamp(lu["at"]) > cutoff]
        titles = [C.TITLES.get(t["title_key"], t["title_key"]) for t in ledger.list_titles(user_id, db_path)
                  if parse_timestamp(t["earned_at"]) > cutoff]
        parts = []
        if levels:
            parts.append(f"reached Lv {max(levels)} ({C.rank_for_level(max(levels))})")
        if titles:
            parts.append("earned title " + ", ".join(titles[:3]))
        return "; ".join(parts)
    except Exception as e:
        logger.warning(f"game: milestones lookup failed: {e}")
        return ""

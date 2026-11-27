"""
app/game/sync.py — turns accountability facts into ledger rows (one dedupe key per source).

Every sync_* function is idempotent: it upserts the row for its key, or deletes it when the
source no longer qualifies (e.g. a done instance reverted to pending, missed corrected to done).
Rows before the awakening day never exist. Penalty zone / soft cap are NOT applied here: replay does.

Hooks call safe_sync_instances / safe_sync_goal, which never raise.
"""
import sqlite3
from contextlib import closing
from datetime import date, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional

from app.accountability import tracker
from app.game import config as C
from app.game import ledger
from app.game.replay import replay
from app.game.stats import classify_stat
from app.utils.logger import get_logger
from app.utils.tz import now_iso, parse_timestamp

logger = get_logger(__name__)

_DAY_FMT = "%Y-%m-%d"


def _d(day: str) -> date:
    return date.fromisoformat(day)


def _iso_week(day: date) -> str:
    y, w, _ = day.isocalendar()
    return f"{y}-W{w:02d}"


def _week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


# ── profile ─────────────────────────────────────────────────────────────
def ensure_profile(user_id: int, db_path: Optional[str] = None) -> Dict[str, Any]:
    """Creates the profile on first access (awakening = the current accountability day)."""
    prof = ledger.get_profile(user_id, db_path)
    if prof:
        return prof
    awakened = tracker.accountability_day()
    if ledger.create_profile(user_id, awakened, db_path):
        try:
            _write_goal_baseline(user_id, db_path)
        except Exception as e:  # pragma: no cover - baseline is best effort
            logger.warning(f"game: goal baseline failed: {e}")
    return ledger.get_profile(user_id, db_path)


def _goal_pct(goal: Dict[str, Any]) -> float:
    raw = goal.get("progress") or 0.0
    try:
        raw = float(raw)
    except (TypeError, ValueError):
        raw = 0.0
    pct = raw * 100 if 0 < raw <= 1.0 else raw
    try:
        pct = max(pct, float(goal.get("progress_pct") or 0))
    except (TypeError, ValueError):
        pass
    return max(0.0, min(100.0, pct))


def _goal_is_done(goal: Dict[str, Any], pct: float) -> bool:
    return (goal.get("status") or "").lower() in ("completed", "done", "achieved") or pct >= 100


def _write_goal_baseline(user_id: int, db_path: Optional[str]) -> None:
    """Goal progress that already existed at awakening is not rewarded later (zero-value rows)."""
    awakened = ledger.get_profile(user_id, db_path)["awakened_on"]
    with closing(ledger.connect(db_path)) as conn:
        goals = [dict(r) for r in conn.execute("SELECT * FROM user_goals WHERE user_id=?", (user_id,))]
    for g in goals:
        pct = _goal_pct(g)
        for m in C.GOAL_MILESTONES:
            if pct >= m:
                ledger.upsert(user_id, f"goal_ms:{g['id']}:{m}", awakened, "goal_milestone", 0, 0,
                              "Baseline at awakening", meta={"baseline": True}, source_id=g["id"], db_path=db_path)
        if _goal_is_done(g, pct):
            ledger.upsert(user_id, f"goal_done:{g['id']}", awakened, "goal_done", 0, 0,
                          "Baseline at awakening", meta={"baseline": True}, source_id=g["id"], db_path=db_path)


# ── stat lookup ─────────────────────────────────────────────────────────
def _stat_for_commitment(conn, comm: Dict[str, Any]) -> str:
    category = None
    if comm.get("goal_id"):
        row = conn.execute("SELECT category FROM user_goals WHERE id=?", (comm["goal_id"],)).fetchone()
        category = row["category"] if row else None
    return classify_stat(category, comm.get("title"), comm.get("description"))


# ── instances ───────────────────────────────────────────────────────────
def instance_effect(kind: str, status: str, priority, streak_after: int, stat: str) -> Optional[Dict[str, int]]:
    """XP/HP for an instance in `status`, or None when it earns/costs nothing."""
    w = C.priority_weight(priority)
    if status == "done":
        if kind == "task":
            xp = C.TASK_XP * w
        elif kind == "directive":
            xp = C.DIRECTIVE_XP * w
        else:
            xp = C.HABIT_XP * w * (1 + min(streak_after, C.STREAK_BONUS_DAYS_CAP) / C.STREAK_BONUS_DIVISOR)
        hp = C.DONE_HP_VITALITY if stat == "vit" else C.DONE_HP
        return {"xp": C.round_half_up(xp), "hp": hp}
    if status == "missed" and kind != "task":
        return {"xp": -C.round_half_up(C.MISSED_XP * w), "hp": -C.MISSED_HP}
    return None


def _streak_timeline(instances: List[Dict[str, Any]]) -> Dict[int, Dict[str, int]]:
    """Mirrors tracker._recompute_streak: done +1, missed resets, others freeze."""
    out, cur = {}, 0
    for inst in sorted(instances, key=lambda i: (i["due_date"], i["id"])):
        before = cur
        if inst["status"] == "done":
            cur += 1
        elif inst["status"] == "missed":
            cur = 0
        out[inst["id"]] = {"before": before, "after": cur}
    return out


def _sync_commitment_from(conn, user_id: int, comm: Dict[str, Any], from_day: str, awakened: str,
                          db_path: Optional[str]) -> None:
    insts = [dict(r) for r in conn.execute(
        "SELECT * FROM commitment_instances WHERE commitment_id=? ORDER BY due_date, id", (comm["id"],))]
    timeline = _streak_timeline(insts)
    stat = _stat_for_commitment(conn, comm)
    kind = comm.get("kind") or "habit"
    for inst in insts:
        if inst["due_date"] < from_day:
            continue
        _sync_one(user_id, comm, inst, timeline[inst["id"]], stat, kind, awakened, db_path)


def _sync_one(user_id, comm, inst, streak, stat, kind, awakened, db_path) -> None:
    key = f"inst:{inst['id']}"
    break_key = f"streak_break:{comm['id']}:{inst['due_date']}"
    effect = None
    if inst["due_date"] >= awakened:
        effect = instance_effect(kind, inst["status"], comm.get("priority", 2), streak["after"], stat)
    if not effect:
        ledger.delete(user_id, key, db_path)
        ledger.delete(user_id, break_key, db_path)
        return
    title = comm.get("title") or "Quest"
    verb = {"done": "Completed", "missed": "Missed"}[inst["status"]]
    ledger.upsert(
        user_id, key, inst["due_date"], "instance", effect["xp"], effect["hp"], f"{verb}: {title}",
        stat=stat, source_id=inst["id"],
        meta={"status": inst["status"], "kind": kind, "commitment_id": comm["id"], "streak": streak["after"]},
        db_path=db_path)
    if inst["status"] == "missed" and kind != "task" and streak["before"] >= C.STREAK_BREAK_MIN:
        ledger.upsert(
            user_id, break_key, inst["due_date"], "streak_break", 0, -C.STREAK_BREAK_HP,
            f"Broke a {streak['before']}-day streak: {title}", source_id=comm["id"],
            meta={"streak": streak["before"]}, db_path=db_path)
    else:
        ledger.delete(user_id, break_key, db_path)


def sync_instance(instance_id: int, db_path: Optional[str] = None) -> bool:
    """Re-score one instance (and later instances of its commitment, whose streak may shift)."""
    with closing(ledger.connect(db_path)) as conn:
        inst = conn.execute("SELECT * FROM commitment_instances WHERE id=?", (instance_id,)).fetchone()
        if not inst:
            return False
        comm = conn.execute("SELECT * FROM commitments WHERE id=?", (inst["commitment_id"],)).fetchone()
        if not comm:
            return False
        inst, comm = dict(inst), dict(comm)
        user_id = inst["user_id"]
        prof = ensure_profile(user_id, db_path)
        _sync_commitment_from(conn, user_id, comm, inst["due_date"], prof["awakened_on"], db_path)
    _after_day_change(user_id, inst["due_date"], prof["awakened_on"], db_path)
    evaluate_titles(user_id, db_path)
    return True


def sync_instances(instance_ids: Iterable[int], db_path: Optional[str] = None) -> int:
    n = 0
    for iid in instance_ids:
        if sync_instance(iid, db_path):
            n += 1
    return n


def safe_sync_instances(instance_ids: Iterable[int], db_path: Optional[str] = None) -> None:
    """Hook entry point: game failures must never break tracking."""
    try:
        sync_instances(list(instance_ids), db_path)
    except Exception as e:
        logger.warning(f"game: instance sync failed: {e}")


def _after_day_change(user_id: int, day: str, awakened: str, db_path: Optional[str]) -> None:
    sync_day_clear(user_id, day, db_path)
    week_end = _week_start(_d(day)) + timedelta(days=6)
    if week_end.isoformat() < tracker.accountability_day():
        sync_weekly(user_id, _week_start(_d(day)).isoformat(), db_path)


# ── daily clear / weekly boss ───────────────────────────────────────────
def sync_day_clear(user_id: int, day: str, db_path: Optional[str] = None) -> bool:
    prof = ensure_profile(user_id, db_path)
    key = f"clear:{day}"
    with closing(ledger.connect(db_path)) as conn:
        rows = conn.execute("SELECT status FROM commitment_instances WHERE user_id=? AND due_date=?",
                            (user_id, day)).fetchall()
    # A deliberate skip is rest, not failure: it neither counts as due nor blocks the clear.
    rows = [r for r in rows if r["status"] != "skipped"]
    due, done = len(rows), sum(1 for r in rows if r["status"] == "done")
    if day >= prof["awakened_on"] and due >= C.DAILY_CLEAR_MIN_DUE and done == due:
        ledger.upsert(user_id, key, day, "daily_clear", C.DAILY_CLEAR_XP, C.DAILY_CLEAR_HP,
                      "Daily clear", meta={"due": due}, db_path=db_path)
        return True
    ledger.delete(user_id, key, db_path)
    return False


def sync_weekly(user_id: int, week_start: str, db_path: Optional[str] = None) -> bool:
    """Weekly boss for the Mon-Sun week starting `week_start` (only once the week is over)."""
    prof = ensure_profile(user_id, db_path)
    start = _d(week_start)
    end = start + timedelta(days=6)
    key = f"weekly:{_iso_week(start)}"
    first = max(week_start, prof["awakened_on"])
    with closing(ledger.connect(db_path)) as conn:
        rows = conn.execute(
            "SELECT status FROM commitment_instances WHERE user_id=? AND due_date>=? AND due_date<=?",
            (user_id, first, end.isoformat())).fetchall()
    rows = [r for r in rows if r["status"] != "skipped"]
    due, done = len(rows), sum(1 for r in rows if r["status"] == "done")
    over = end.isoformat() < tracker.accountability_day()
    if (over and due >= C.WEEKLY_BOSS_MIN_DUE and done * 100 >= C.WEEKLY_BOSS_PCT * due):
        ledger.upsert(user_id, key, end.isoformat(), "weekly_boss", C.WEEKLY_BOSS_XP, 0,
                      "Weekly boss defeated", meta={"done": done, "due": due}, db_path=db_path)
        return True
    ledger.delete(user_id, key, db_path)
    return False


# ── goals ───────────────────────────────────────────────────────────────
def sync_goal(goal_id: int, db_path: Optional[str] = None) -> bool:
    with closing(ledger.connect(db_path)) as conn:
        row = conn.execute("SELECT * FROM user_goals WHERE id=?", (goal_id,)).fetchone()
    if not row:
        return False
    goal = dict(row)
    user_id = goal["user_id"]
    prof = ensure_profile(user_id, db_path)
    day = tracker.accountability_day()
    stat = classify_stat(goal.get("category"), goal.get("title"))
    pct = _goal_pct(goal)
    title = goal.get("title") or "Goal"

    def apply(key: str, qualifies: bool, source_type: str, xp: int, reason: str, meta: Dict[str, Any]):
        existing = ledger.get_row(user_id, key, db_path)
        if existing and (existing.get("meta") or {}).get("baseline"):
            return
        if qualifies:
            if existing:
                return                      # once per milestone: keep the day it was earned
            ledger.upsert(user_id, key, day, source_type, xp, 0, reason, stat=stat,
                          source_id=goal_id, meta=meta, db_path=db_path)
        elif existing:
            ledger.delete(user_id, key, db_path)

    finished = _goal_is_done(goal, pct)
    for m in C.GOAL_MILESTONES:        # finishing a goal passes every milestone below it
        apply(f"goal_ms:{goal_id}:{m}", pct >= m or finished, "goal_milestone",
              C.GOAL_MILESTONE_XP, f"{m}% of goal: {title}", {"pct": m})
    apply(f"goal_done:{goal_id}", finished, "goal_done", C.GOAL_DONE_XP,
          f"Boss defeated: {title}", {})
    evaluate_titles(user_id, db_path)
    return True


def safe_sync_goal(goal_id: int, db_path: Optional[str] = None) -> None:
    try:
        sync_goal(goal_id, db_path)
    except Exception as e:
        logger.warning(f"game: goal sync failed: {e}")


# ── overdue tasks ───────────────────────────────────────────────────────
def sync_overdue(user_id: int, day: str, db_path: Optional[str] = None) -> int:
    prof = ensure_profile(user_id, db_path)
    changed = 0
    with closing(ledger.connect(db_path)) as conn:
        tasks = [dict(r) for r in conn.execute(
            "SELECT * FROM commitments WHERE user_id=? AND kind='task' AND COALESCE(deadline_date,'')<>''",
            (user_id,))]
        for t in tasks:
            deadline = t["deadline_date"]
            key = f"overdue:{t['id']}"
            if deadline >= day or deadline < prof["awakened_on"]:
                continue
            done = conn.execute(
                "SELECT due_date, completed_at FROM commitment_instances WHERE commitment_id=? AND status='done'",
                (t["id"],)).fetchall()
            on_time = any(_done_day(r) <= deadline for r in done)
            if on_time:
                ledger.delete(user_id, key, db_path)
                continue
            if not t["is_active"] and not done:
                continue                    # dropped before it was due: not a failure
            stat = _stat_for_commitment(conn, t)
            w = C.priority_weight(t.get("priority", 2))
            game_day = (_d(deadline) + timedelta(days=1)).isoformat()
            if ledger.upsert(user_id, key, game_day, "overdue", -C.round_half_up(C.OVERDUE_XP * w),
                             -C.OVERDUE_HP, f"Overdue: {t['title']}", stat=stat, source_id=t["id"],
                             db_path=db_path):
                changed += 1
    return changed


def _done_day(inst_row) -> str:
    stamp = inst_row["completed_at"]
    if stamp:
        try:
            return tracker.accountability_day(parse_timestamp(stamp).replace(tzinfo=None))
        except Exception:
            pass
    return inst_row["due_date"]


# ── idle ────────────────────────────────────────────────────────────────
def _chat_days(user_id: int, db_path: Optional[str]) -> List[str]:
    with closing(ledger.connect(db_path)) as conn:
        try:
            rows = conn.execute(
                """SELECT m.created_at FROM chat_messages m
                   JOIN chat_sessions s ON s.session_hash = m.session_hash
                   WHERE s.user_id=? AND m.role='user'
                     AND m.created_at >= datetime('now','-90 days')""", (user_id,)).fetchall()
        except sqlite3.Error:
            return []
    days = set()
    for r in rows:
        try:
            ist = parse_timestamp(r["created_at"], naive_timezone=timezone.utc)
            days.add(tracker.accountability_day(ist.replace(tzinfo=None)))
        except Exception:
            continue
    return sorted(days)


def sync_idle(user_id: int, day: str, db_path: Optional[str] = None) -> bool:
    """-5 HP for each idle day beyond the 3rd without chat activity, at most 3 per gap."""
    prof = ensure_profile(user_id, db_path)
    key = f"idle:{day}"
    if day < prof["awakened_on"]:
        ledger.delete(user_id, key, db_path)
        return False
    seen = [d for d in _chat_days(user_id, db_path) if d <= day]
    ref = max([prof["awakened_on"]] + seen[-1:])
    extra = (_d(day) - _d(ref)).days - C.IDLE_AFTER_DAYS
    if 1 <= extra <= C.IDLE_MAX_DAYS:
        ledger.upsert(user_id, key, day, "idle", 0, -C.IDLE_HP,
                      f"No contact for {extra + C.IDLE_AFTER_DAYS} days", db_path=db_path)
        return True
    ledger.delete(user_id, key, db_path)
    return False


# ── daily tick ──────────────────────────────────────────────────────────
CATCH_UP_DAYS = 7


def daily_tick(user_id: int, day: Optional[str] = None, db_path: Optional[str] = None) -> Dict[str, Any]:
    """
    Idempotent; safe to run on every scheduler pass. For the active day: HP regen. For the last
    week of finished days: daily clear, idle penalty, weekly boss (Mon-Sun weeks), and overdue tasks.
    """
    prof = ensure_profile(user_id, db_path)
    day = day or tracker.accountability_day()
    today = _d(day)
    awakened = _d(prof["awakened_on"])
    start = max(awakened, today - timedelta(days=CATCH_UP_DAYS))
    d = start
    while d <= today:
        ds = d.isoformat()
        ledger.upsert(user_id, f"regen:{ds}", ds, "regen", 0, C.DAILY_REGEN_HP, "New day: rest and recover",
                      db_path=db_path)
        if d < today:
            sync_day_clear(user_id, ds, db_path)
            sync_idle(user_id, ds, db_path)
            if d.weekday() == 6:
                sync_weekly(user_id, _week_start(d).isoformat(), db_path)
        d += timedelta(days=1)
    overdue = sync_overdue(user_id, day, db_path)
    evaluate_titles(user_id, db_path)
    return {"day": day, "overdue": overdue}


def safe_daily_tick(user_id: int, day: Optional[str] = None, db_path: Optional[str] = None) -> None:
    try:
        daily_tick(user_id, day, db_path)
    except Exception as e:
        logger.warning(f"game: daily tick failed: {e}")


# ── titles ──────────────────────────────────────────────────────────────
def evaluate_titles(user_id: int, db_path: Optional[str] = None) -> List[str]:
    """Awards any newly earned titles (never removes). Returns the new keys."""
    prof = ledger.get_profile(user_id, db_path)
    if not prof:
        return []
    rows = ledger.list_rows(user_id, db_path)
    result = replay(rows, prof.get("peak_level") or 1)
    if result.level > (prof.get("peak_level") or 1):
        ledger.update_profile(user_id, db_path, peak_level=result.level)

    done = [r for r in rows if r["source_type"] == "instance" and (r.get("meta") or {}).get("status") == "done"]
    clears = sum(1 for r in rows if r["source_type"] == "daily_clear")
    best_streak = max([(r.get("meta") or {}).get("streak", 0) for r in done] or [0])
    earned = set()
    if done:
        earned.add("first_quest")
    for n in (1, 7, 30):
        if clears >= n:
            earned.add(f"daily_clear_{n}")
    for n in (7, 30, 100):
        if best_streak >= n:
            earned.add(f"streak_{n}")
    if any(r["source_type"] == "goal_done" and not (r.get("meta") or {}).get("baseline") for r in rows):
        earned.add("boss_slayer")
    if sum(1 for r in rows if r["source_type"] == "weekly_boss") >= 4:
        earned.add("weekly_boss_4")
    if result.zone_clears >= 1:
        earned.add("risen")
    if any(r["source_type"] == "breakdown" for r in rows):
        earned.add("honest_voice")
    for first, rank in C.RANKS[1:]:
        if result.level >= first:
            earned.add(C.rank_title_key(rank))
    new = [k for k in earned if ledger.award_title(user_id, k, db_path)]
    return sorted(new)

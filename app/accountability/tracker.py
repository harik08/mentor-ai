"""
app/accountability/tracker.py — Daily tracker orchestration: materialization,
day view aggregation, status recording with streak rules and friction prompts,
and rollover expiration.
"""
import os
import json
import sqlite3
from contextlib import closing
from typing import Optional, Dict, Any, List
from datetime import datetime, date, timedelta, time

from app.accountability import store
from app.accountability.schedule import fires_on
from app.utils.logger import get_logger

logger = get_logger(__name__)

# Single source of truth constants
ACC_DAY_ROLLOVER_HOUR = 2  # The accountability day for date D runs until D+1 02:00 IST
ACC_SKIP_WARN_COUNT = 3    # Number of skips in 30d before displaying a friction warning


from app.utils.tz import now_ist_naive, now_iso


def instance_due_datetime(instance):
    """Timed occurrences before rollover belong to the end of their accountability day."""
    clock = time.fromisoformat(instance['due_time']) if instance.get('due_time') else time(ACC_DAY_ROLLOVER_HOUR)
    day = date.fromisoformat(instance['due_date'])
    if not instance.get('due_time') or clock.hour < ACC_DAY_ROLLOVER_HOUR:
        day += timedelta(days=1)
    return datetime.combine(day, clock)

def accountability_day(now_ist: Optional[datetime] = None) -> str:
    """
    Returns the active accountability date string 'YYYY-MM-DD'.
    Before ACC_DAY_ROLLOVER_HOUR (02:00 AM), it returns yesterday's date.
    This is the ONLY place in the codebase where the active accountability day is decided.
    """
    if now_ist is None:
        now_ist = now_ist_naive()
    if now_ist.hour < ACC_DAY_ROLLOVER_HOUR:
        return (now_ist.date() - timedelta(days=1)).isoformat()
    return now_ist.date().isoformat()


def materialize_day(user_id: int, day: Optional[str] = None, db_path: Optional[str] = None) -> int:
    """
    Inserts a commitment_instance for every active commitment whose schedule fires on `day`.
    Idempotent due to UNIQUE(commitment_id, due_date) constraint in store.upsert_instance.
    Returns the number of instances created / checked.
    """
    if db_path is None:
        db_path = store.DB_PATH
    if not day:
        day = accountability_day()
    
    try:
        day_date = date.fromisoformat(day)
    except ValueError:
        logger.error(f"Invalid date format for materialization: {day}")
        return 0
    
    active_commitments = store.list_active_commitments(user_id, db_path=db_path)
    count = 0
    
    for comm in active_commitments:
        try:
            start_d = date.fromisoformat(comm["start_date"]) if comm["start_date"] else day_date
            end_d = date.fromisoformat(comm["end_date"]) if comm["end_date"] else None
        except ValueError:
            start_d = day_date
            end_d = None
            
        if fires_on(comm["schedule_json"], day_date, start_d, end_d):
            inst_id = store.upsert_instance(
                commitment_id=comm["id"],
                user_id=user_id,
                due_date=day,
                due_time=comm.get("time_of_day") or "",
                db_path=db_path
            )
            if inst_id > 0:
                count += 1
                
    return count


def get_day_view(user_id: int, day: Optional[str] = None, db_path: Optional[str] = None) -> Dict[str, Any]:
    """
    Retrieves the day view for `day` (materializing it first).
    Returns items, summary counts, and completion rate.
    """
    if db_path is None:
        db_path = store.DB_PATH
    if not day:
        day = accountability_day()
        
    materialize_day(user_id, day, db_path=db_path)
    
    instances = store.list_instances(user_id, start_date=day, end_date=day, db_path=db_path)
    items = []
    counts = {
        "total": 0,
        "done": 0,
        "pending": 0,
        "skipped": 0,
        "missed": 0,
        "unknown": 0
    }
    
    for inst in instances:
        comm = store.get_commitment(inst["commitment_id"], db_path=db_path) or {}
        status = inst["status"]
        if status in counts:
            counts[status] += 1
        counts["total"] += 1
        
        goal_title = ""
        if comm.get("goal_id"):
            try:
                with sqlite3.connect(db_path) as conn:
                    conn.row_factory = sqlite3.Row
                    cur = conn.execute("SELECT title FROM user_goals WHERE id = ?", (comm["goal_id"],))
                    g_row = cur.fetchone()
                    if g_row:
                        goal_title = g_row["title"]
            except Exception:
                pass
                
        items.append({
            "instance_id": inst["id"],
            "commitment_id": inst["commitment_id"],
            "title": comm.get("title", "Untitled Commitment"),
            "description": comm.get("description", ""),
            "due_time": inst.get("due_time") or comm.get("time_of_day", ""),
            "status": inst["status"],
            "kind": comm.get("kind", "habit"),
            "source": comm.get("source", "user"),
            "streak": comm.get("current_streak", 0),
            "longest_streak": comm.get("longest_streak", 0),
            "goal_title": goal_title,
            "note": inst.get("note", ""),
            "skip_reason": inst.get("skip_reason", ""),
            "completed_at": inst.get("completed_at"),
            "notified_at": inst.get("notified_at"),
            "reminder_count": inst.get("reminder_count", 0)
        })
        
    completion_rate = (counts["done"] / counts["total"]) if counts["total"] > 0 else 0.0
    
    return {
        "date": day,
        "items": items,
        "counts": counts,
        "completion_rate": round(completion_rate, 2)
    }


def get_skip_intent(instance_id: int, db_path: Optional[str] = None) -> Dict[str, Any]:
    """
    Returns friction payload before allowing a skip action.
    Pure DB query, zero LLM calls.
    """
    if db_path is None:
        db_path = store.DB_PATH
    inst = store.get_instance(instance_id, db_path=db_path)
    if not inst:
        raise ValueError(f"Instance {instance_id} not found")
        
    comm = store.get_commitment(inst["commitment_id"], db_path=db_path)
    if not comm:
        raise ValueError(f"Commitment for instance {instance_id} not found")
        
    # Count skips in last 30 days
    cutoff_date = (date.today() - timedelta(days=30)).isoformat()
    skips_30d = 0
    try:
        with sqlite3.connect(db_path) as conn:
            cur = conn.execute(
                "SELECT COUNT(*) FROM commitment_instances WHERE commitment_id = ? AND status = 'skipped' AND due_date >= ?",
                (comm["id"], cutoff_date)
            )
            skips_30d = cur.fetchone()[0]
    except Exception as e:
        logger.error(f"Error counting skips for commitment {comm['id']}: {e}")
        
    streak = comm.get("current_streak", 0)
    warning = f"You've skipped this {skips_30d} times in the last 30 days." if skips_30d >= ACC_SKIP_WARN_COUNT else ""
    prompt = f"You're on a {streak}-day streak. Skipping freezes it, it won't reset." if streak > 0 else "Skipping logs a deliberate pause for today."
    
    return {
        "instance_id": instance_id,
        "commitment_id": comm["id"],
        "title": comm["title"],
        "current_streak": streak,
        "skips_last_30d": skips_30d,
        "prompt": prompt,
        "warning": warning,
        "reason_required": True,
        "options": ["not_today", "rest_day", "blocked", "changed_plan", "other"]
    }


def _recompute_streak(conn, comm, preserve_imported=False):
    rows = conn.execute('SELECT due_date,status FROM commitment_instances WHERE commitment_id=? ORDER BY due_date,id', (comm['id'],)).fetchall()
    current = comm['current_streak'] if preserve_imported and not any(row['status'] in ('done','missed') for row in rows) else 0
    longest = comm['longest_streak']
    last_completed = ''
    for row in rows:
        if row['status'] == 'done':
            current += 1
            longest = max(longest,current)
            last_completed = row['due_date']
        elif row['status'] == 'missed':
            current = 0
    conn.execute('UPDATE commitments SET current_streak=?,longest_streak=?,last_completed_on=? WHERE id=?',
                 (current,longest,last_completed,comm['id']))


def _game_sync(instance_ids, db_path):
    """Leveling hook, called after commit; failures never break tracking."""
    try:
        from app.game.sync import safe_sync_instances
        safe_sync_instances(instance_ids, db_path)
    except Exception as e:
        logger.warning(f"game sync hook failed: {e}")


def record_status(
    instance_id: int,
    status: str,
    note: str = "",
    recorded_by: str = "user",
    skip_confirmed: bool = False,
    skip_reason: str = "",
    db_path: Optional[str] = None
) -> Dict[str, Any]:
    """
    Validates status ∈ {done, skipped, missed, pending}.
    Enforces reliability contracts:
      - 'done' can only be recorded by user (never system / LLM).
      - 'skipped' requires skip_confirmed=True and a non-empty skip_reason.
    Recomputes streaks deterministically and updates the commitment and instance.
    Returns the updated instance dict.
    """
    if db_path is None:
        db_path = store.DB_PATH
    valid_statuses = {"done", "skipped", "missed", "pending"}
    if status not in valid_statuses:
        raise ValueError(f"Invalid status '{status}'. Must be one of {valid_statuses}")
        
    if status == "done" and recorded_by != "user":
        logger.error(f"Reliability violation: system attempted to mark instance {instance_id} as done.")
        raise PermissionError("The system or AI cannot mark an instance done. Only the user can confirm completion.")
        
    if status == "skipped":
        if not skip_confirmed:
            raise ValueError("Skipping requires explicit confirmation via skip-intent friction flow.")
        if not skip_reason or not skip_reason.strip():
            raise ValueError("A non-empty skip_reason is required to skip an instance.")
            
    # One transaction makes retries, concurrent clicks, and older corrections consistent.
    with closing(store._get_conn(db_path)) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        inst = conn.execute('SELECT * FROM commitment_instances WHERE id=?', (instance_id,)).fetchone()
        if not inst:
            raise ValueError(f'Instance {instance_id} not found')
        comm = conn.execute('SELECT * FROM commitments WHERE id=?', (inst['commitment_id'],)).fetchone()
        if not comm:
            raise ValueError('Parent commitment not found')
        completed_at = (inst['completed_at'] or now_iso()) if status == 'done' else None
        conn.execute("""UPDATE commitment_instances SET status=?,note=?,recorded_by=?,completed_at=?,skip_reason=? WHERE id=?""",
                     (status,note,recorded_by,completed_at,skip_reason,instance_id))
        # Preserve an imported streak if its historical occurrences are unavailable.
        _recompute_streak(conn, comm, preserve_imported=inst['status'] != 'done')
        updated = dict(conn.execute('SELECT * FROM commitment_instances WHERE id=?', (instance_id,)).fetchone())
    _game_sync([instance_id], db_path)
    return updated


def close_expired_instances(user_id: int, now_ist: Optional[datetime] = None, db_path: Optional[str] = None) -> int:
    """
    Runs past the 02:00 rollover for the previous accountability day:
      - pending -> missed  if notified_at IS NOT NULL (user was notified, did not respond)
      - pending -> unknown if notified_at IS NULL (user was never reached)
    Returns the number of instances closed.
    """
    if db_path is None:
        db_path = store.DB_PATH
    active_day = accountability_day(now_ist)
    closed_count = 0
    closed_ids = []
    
    try:
        with sqlite3.connect(db_path) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute('BEGIN IMMEDIATE')
            cursor = conn.execute(
                "SELECT * FROM commitment_instances WHERE user_id = ? AND status = 'pending' AND due_date < ?",
                (user_id, active_day)
            )
            rows = cursor.fetchall()
            
            for row in rows:
                inst_id = row["id"]
                comm_id = row["commitment_id"]
                if row["notified_at"] is not None:
                    conn.execute("UPDATE commitment_instances SET status = 'missed' WHERE id = ?", (inst_id,))
                else:
                    # Unknown -> freeze streak
                    conn.execute("UPDATE commitment_instances SET status = 'unknown' WHERE id = ?", (inst_id,))
                closed_count += 1
                closed_ids.append(inst_id)
            for comm_id in {row['commitment_id'] for row in rows}:
                comm = conn.execute('SELECT * FROM commitments WHERE id=?', (comm_id,)).fetchone()
                _recompute_streak(conn, comm, preserve_imported=True)
            conn.commit()
    except Exception as e:
        logger.error(f"Error closing expired instances for user {user_id}: {e}")
        closed_ids = []
        
    if closed_ids:
        _game_sync(closed_ids, db_path)
    return closed_count

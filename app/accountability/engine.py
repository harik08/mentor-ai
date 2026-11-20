"""
app/accountability/engine.py — Deterministic, pure-database Accountability Engine.
Zero LLM imports, zero router imports, zero network calls.
Computes the complete, high-signal AccountabilityState for a user.
"""
import sqlite3
from typing import Optional, Dict, Any, List
from datetime import datetime, date, timedelta, timezone

from app.config.settings import settings
from app.accountability import store, tracker
from app.accountability.models import AccountabilityState
from app.utils.logger import get_logger

logger = get_logger(__name__)


from app.utils.tz import now_ist_naive, parse_timestamp

def compute_state(
    user_id: int,
    now_ist: Optional[datetime] = None,
    db_path: Optional[str] = None,
    previous_interaction_at: Optional[str] = None
) -> AccountabilityState:
    """
    Deterministically computes the complete AccountabilityState for a user.
    Executes fast indexed queries against SQLite in < 50ms.
    """
    if db_path is None:
        db_path = store.DB_PATH
    if now_ist is None:
        now_ist = now_ist_naive()
        
    active_day_str = tracker.accountability_day(now_ist)
    active_date = date.fromisoformat(active_day_str)
    
    # 1. Materialize today's instances first so today is up-to-date
    tracker.materialize_day(user_id, active_day_str, db_path=db_path)
    
    # Precompute date boundaries
    yesterday_str = (active_date - timedelta(days=1)).isoformat()
    d7_ago_str = (active_date - timedelta(days=6)).isoformat()
    deadline_horizon_str = (active_date + timedelta(days=getattr(settings, "ACC_DEADLINE_HORIZON_DAYS", 3))).isoformat()
    stalled_cutoff_str = (active_date - timedelta(days=getattr(settings, "ACC_STALLED_GOAL_DAYS", 7))).isoformat()
    streak_min = getattr(settings, "ACC_STREAK_HIGHLIGHT_MIN", 3)
    repeat_fail_min = getattr(settings, "ACC_REPEATED_FAIL_DAYS", 3)
    
    due_today = []
    completed_today = []
    missed_yesterday = []
    overdue = []
    repeated_failures = []
    streaks = []
    upcoming_deadlines = []
    stalled_goals = []
    active_goals = []
    completed_goals_recent = []
    unresolved = []
    last_checkin_hours = None
    compliance_7d = None
    
    try:
        with sqlite3.connect(db_path) as conn:
            conn.row_factory = sqlite3.Row
            
            # A. Today's instances (due_today, completed_today)
            cur = conn.execute('''
                SELECT ci.*, c.title, c.kind, c.priority, c.current_streak
                FROM commitment_instances ci
                JOIN commitments c ON c.id = ci.commitment_id
                WHERE ci.user_id = ? AND ci.due_date = ?
                ORDER BY c.priority ASC, ci.due_time ASC
            ''', (user_id, active_day_str))
            for row in cur.fetchall():
                item = dict(row)
                if row["status"] == "pending":
                    due = tracker.instance_due_datetime(item)
                    difference = (due - now_ist).total_seconds()
                    item['timing'] = 'today' if not item.get('due_time') else 'later' if difference > 0 else 'now' if difference >= -60 else 'overdue'
                    due_today.append(item)
                elif row["status"] == "done":
                    completed_today.append(item)
                    
            # B. Missed yesterday
            cur = conn.execute('''
                SELECT ci.*, c.title, c.kind
                FROM commitment_instances ci
                JOIN commitments c ON c.id = ci.commitment_id
                WHERE ci.user_id = ? AND ci.due_date = ? AND ci.status = 'missed'
            ''', (user_id, yesterday_str))
            missed_yesterday = [dict(r) for r in cur.fetchall()]
            
            # C. Overdue tasks
            cur = conn.execute('''
                SELECT ci.*, c.title, c.deadline_date
                FROM commitment_instances ci
                JOIN commitments c ON c.id = ci.commitment_id
                WHERE ci.user_id = ? AND ci.due_date < ? AND ci.status IN ('pending', 'missed')
                AND (c.kind = 'task' OR (c.deadline_date != '' AND c.deadline_date < ?))
            ''', (user_id, active_day_str, active_day_str))
            overdue = [dict(r) for r in cur.fetchall()]
            
            # D. Unresolved (past instances with status='unknown')
            cur = conn.execute('''
                SELECT ci.*, c.title
                FROM commitment_instances ci
                JOIN commitments c ON c.id = ci.commitment_id
                WHERE ci.user_id = ? AND ci.due_date < ? AND ci.status = 'unknown'
                ORDER BY ci.due_date DESC LIMIT 10
            ''', (user_id, active_day_str))
            unresolved = [dict(r) for r in cur.fetchall()]
            
            # E. Streaks (active commitments with current_streak >= streak_min)
            cur = conn.execute('''
                SELECT id as commitment_id, title, kind, current_streak, longest_streak
                FROM commitments
                WHERE user_id = ? AND is_active = 1 AND current_streak >= ?
                ORDER BY current_streak DESC
            ''', (user_id, streak_min))
            streaks = [dict(r) for r in cur.fetchall()]
            
            # F. Repeated Failures (commitments with >= repeat_fail_min misses in last 7 days)
            cur = conn.execute('''
                SELECT c.id as commitment_id, c.title, COUNT(ci.id) as miss_count
                FROM commitment_instances ci
                JOIN commitments c ON c.id = ci.commitment_id
                WHERE ci.user_id = ? AND ci.status = 'missed' AND ci.due_date >= ? AND ci.due_date <= ?
                GROUP BY c.id, c.title
                HAVING miss_count >= ?
            ''', (user_id, d7_ago_str, active_day_str, repeat_fail_min))
            repeated_failures = [dict(r) for r in cur.fetchall()]
            
            # G. Upcoming Deadlines
            cur = conn.execute('''
                SELECT id as commitment_id, title, kind, deadline_date, priority
                FROM commitments
                WHERE user_id = ? AND is_active = 1 AND deadline_date != ''
                AND deadline_date >= ? AND deadline_date <= ?
                ORDER BY deadline_date ASC
            ''', (user_id, active_day_str, deadline_horizon_str))
            upcoming_deadlines = [dict(r) for r in cur.fetchall()]
            
            # H. Stalled Goals (active goals with no activity in >= 7 days)
            cur = conn.execute('''
                SELECT id, title, category, progress_pct, progress, last_activity_at, created_at
                FROM user_goals
                WHERE user_id = ? AND status = 'active'
                AND (
                    (last_activity_at IS NOT NULL AND date(last_activity_at) <= ?)
                    OR (last_activity_at IS NULL AND date(created_at) <= ?)
                )
            ''', (user_id, stalled_cutoff_str, stalled_cutoff_str))
            stalled_goals = [dict(r) for r in cur.fetchall()]
            active_goals = [dict(row) for row in conn.execute('SELECT id,title,category,created_at,updated_at,progress FROM user_goals WHERE user_id=? AND status=\'active\'', (user_id,))]
            
            # I. Completed Goals Recent (completed within last 7 days)
            cur = conn.execute('''
                SELECT id, title, category, updated_at
                FROM user_goals
                WHERE user_id = ? AND status = 'completed'
                AND date(updated_at) >= ?
            ''', (user_id, d7_ago_str))
            completed_goals_recent = [dict(r) for r in cur.fetchall()]
            
            # J. 7-Day Compliance: done / (done + missed)
            # Excludes skipped and unknown from both numerator and denominator
            cur = conn.execute('''
                SELECT 
                    SUM(CASE WHEN status = 'done' THEN 1 ELSE 0 END) as done_count,
                    SUM(CASE WHEN status = 'missed' THEN 1 ELSE 0 END) as missed_count
                FROM commitment_instances
                WHERE user_id = ? AND due_date >= ? AND due_date <= ?
            ''', (user_id, d7_ago_str, active_day_str))
            comp_row = cur.fetchone()
            if comp_row:
                done_c = comp_row["done_count"] or 0
                missed_c = comp_row["missed_count"] or 0
                total_rated = done_c + missed_c
                if total_rated > 0:
                    compliance_7d = round(done_c / total_rated, 2)
                    
            # K. Last Checkin Hours
            last_msg_at = previous_interaction_at if previous_interaction_at is not None else store.get_last_user_message_at(user_id, db_path=db_path)
            if last_msg_at:
                try:
                    # Parse timestamp (handles 'YYYY-MM-DD HH:MM:SS' or ISO)
                    msg_dt = parse_timestamp(last_msg_at, naive_timezone=timezone.utc).replace(tzinfo=None)
                    diff_seconds = (now_ist - msg_dt).total_seconds()
                    if diff_seconds >= 0:
                        last_checkin_hours = round(diff_seconds / 3600.0, 1)
                except Exception as ex:
                    logger.warning("Could not parse previous interaction timestamp")
                    
    except Exception as e:
        logger.error(f"Error computing accountability state for user {user_id}: {e}")
        
    return AccountabilityState(
        date=active_day_str,
        due_today=due_today,
        completed_today=completed_today,
        missed_yesterday=missed_yesterday,
        overdue=overdue,
        repeated_failures=repeated_failures,
        streaks=streaks,
        upcoming_deadlines=upcoming_deadlines,
        stalled_goals=stalled_goals,
        active_goals=active_goals,
        completed_goals_recent=completed_goals_recent,
        last_checkin_hours=last_checkin_hours,
        compliance_7d=compliance_7d,
        unresolved=unresolved
    )

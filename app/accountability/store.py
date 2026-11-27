"""
app/accountability/store.py — Repository layer for the Accountability Architecture.
Direct SQLite queries for commitments, commitment_instances, and accountability_events.
No LLM, router, or scheduler dependencies.
"""
import os
import json
import sqlite3
from typing import Optional, List, Dict, Any, Union
from datetime import datetime, date

from app.config.paths import DB_PATH
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _get_conn(db_path: Optional[str] = None) -> sqlite3.Connection:
    if db_path is None:
        db_path = DB_PATH
    conn = sqlite3.connect(db_path, timeout=15.0)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=15000")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.row_factory = sqlite3.Row
    return conn


# ─────────────────────────────────────────────────────────────
# 1. Commitments CRUD
# ─────────────────────────────────────────────────────────────

def create_commitment(
    user_id: int,
    title: str,
    description: str = "",
    kind: str = "habit",
    source: str = "user",
    schedule_json: str = '{"freq":"daily"}',
    time_of_day: str = "",
    grace_minutes: int = 0,
    start_date: str = "",
    end_date: str = "",
    deadline_date: str = "",
    priority: int = 2,
    goal_id: Optional[int] = None,
    db_path: Optional[str] = None,
    action_key: Optional[str] = None
) -> int:
    """Creates a new commitment and returns its auto-incremented ID."""
    if not start_date:
        # The accountability day (IST, rolls over at 02:00), so a commitment made at 01:00 shows up today.
        from app.accountability.tracker import accountability_day
        start_date = accountability_day()
    try:
        with _get_conn(db_path) as conn:
            conn.execute('BEGIN IMMEDIATE')
            if action_key:
                existing = conn.execute('SELECT id FROM commitments WHERE user_id=? AND action_key=?', (user_id, action_key)).fetchone()
                if existing:
                    return existing[0]
            cursor = conn.execute('''
                INSERT INTO commitments (
                    user_id, goal_id, title, description, kind, source,
                    schedule_json, time_of_day, grace_minutes, start_date,
                    end_date, deadline_date, is_active, priority, action_key
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            ''', (
                user_id, goal_id, title, description, kind, source,
                schedule_json, time_of_day, grace_minutes, start_date,
                end_date, deadline_date, priority, action_key
            ))
            conn.commit()
            return cursor.lastrowid
    except Exception as e:
        logger.error(f"Error creating commitment for user {user_id}: {e}")
        raise


def update_commitment(commitment_id: int, db_path: Optional[str] = None, **fields) -> bool:
    """Updates fields of an existing commitment."""
    if not fields:
        return False
    allowed_fields = {
        "title", "description", "kind", "source", "schedule_json",
        "time_of_day", "grace_minutes", "start_date", "end_date",
        "deadline_date", "is_active", "priority", "current_streak",
        "longest_streak", "last_completed_on", "goal_id"
    }
    updates = []
    params = []
    for k, v in fields.items():
        if k in allowed_fields:
            updates.append(f"{k} = ?")
            params.append(v)
    if not updates:
        return False
    updates.append("updated_at = CURRENT_TIMESTAMP")
    params.append(commitment_id)
    query = f"UPDATE commitments SET {', '.join(updates)} WHERE id = ?"
    try:
        with _get_conn(db_path) as conn:
            cursor = conn.execute(query, tuple(params))
            conn.commit()
            return cursor.rowcount > 0
    except Exception as e:
        logger.error(f"Error updating commitment {commitment_id}: {e}")
        return False


def get_commitment(commitment_id: int, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Retrieves a single commitment by its ID."""
    try:
        with _get_conn(db_path) as conn:
            cursor = conn.execute("SELECT * FROM commitments WHERE id = ?", (commitment_id,))
            row = cursor.fetchone()
            return dict(row) if row else None
    except Exception as e:
        logger.error(f"Error fetching commitment {commitment_id}: {e}")
        return None


def list_active_commitments(user_id: int, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Retrieves all active commitments for a user."""
    try:
        with _get_conn(db_path) as conn:
            cursor = conn.execute(
                "SELECT * FROM commitments WHERE user_id = ? AND is_active = 1 ORDER BY priority ASC, id ASC",
                (user_id,)
            )
            return [dict(r) for r in cursor.fetchall()]
    except Exception as e:
        logger.error(f"Error listing active commitments for user {user_id}: {e}")
        return []


def list_all_commitments(user_id: int, include_inactive: bool = False, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Retrieves commitments for a user, optionally including inactive."""
    try:
        with _get_conn(db_path) as conn:
            if include_inactive:
                cursor = conn.execute(
                    "SELECT * FROM commitments WHERE user_id = ? ORDER BY is_active DESC, priority ASC, id ASC",
                    (user_id,)
                )
            else:
                cursor = conn.execute(
                    "SELECT * FROM commitments WHERE user_id = ? AND is_active = 1 ORDER BY priority ASC, id ASC",
                    (user_id,)
                )
            return [dict(r) for r in cursor.fetchall()]
    except Exception as e:
        logger.error(f"Error listing commitments for user {user_id}: {e}")
        return []


def deactivate_commitment(commitment_id: int, db_path: Optional[str] = None) -> bool:
    """Soft-deactivates a commitment by setting is_active = 0. Never deletes."""
    return update_commitment(commitment_id, db_path=db_path, is_active=0)


# ─────────────────────────────────────────────────────────────
# 2. Commitment Instances
# ─────────────────────────────────────────────────────────────

def upsert_instance(
    commitment_id: int,
    user_id: int,
    due_date: str,
    due_time: str = "",
    db_path: Optional[str] = None
) -> int:
    """
    Inserts a commitment instance with status='pending' if not already present.
    Idempotent due to UNIQUE(commitment_id, due_date) constraint.
    Returns the instance ID.
    """
    try:
        with _get_conn(db_path) as conn:
            conn.execute('''
                INSERT OR IGNORE INTO commitment_instances (
                    commitment_id, user_id, due_date, due_time, status
                ) VALUES (?, ?, ?, ?, 'pending')
            ''', (commitment_id, user_id, due_date, due_time))
            conn.commit()
            
            cursor = conn.execute(
                "SELECT id FROM commitment_instances WHERE commitment_id = ? AND due_date = ?",
                (commitment_id, due_date)
            )
            row = cursor.fetchone()
            return row["id"] if row else -1
    except Exception as e:
        logger.error(f"Error upserting instance for commitment {commitment_id} on {due_date}: {e}")
        return -1


def get_instance(instance_id: int, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Retrieves a single commitment instance by ID."""
    try:
        with _get_conn(db_path) as conn:
            cursor = conn.execute("SELECT * FROM commitment_instances WHERE id = ?", (instance_id,))
            row = cursor.fetchone()
            return dict(row) if row else None
    except Exception as e:
        logger.error(f"Error fetching instance {instance_id}: {e}")
        return None


def get_instance_by_commitment_and_date(commitment_id: int, due_date: str, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Retrieves a specific instance by commitment_id and due_date."""
    try:
        with _get_conn(db_path) as conn:
            cursor = conn.execute(
                "SELECT * FROM commitment_instances WHERE commitment_id = ? AND due_date = ?",
                (commitment_id, due_date)
            )
            row = cursor.fetchone()
            return dict(row) if row else None
    except Exception as e:
        logger.error(f"Error fetching instance for commitment {commitment_id} on {due_date}: {e}")
        return None


def list_instances(
    user_id: int,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    statuses: Optional[List[str]] = None,
    db_path: Optional[str] = None
) -> List[Dict[str, Any]]:
    """Lists commitment instances for a user within an optional date range and status filter."""
    query = "SELECT * FROM commitment_instances WHERE user_id = ?"
    params: List[Any] = [user_id]
    
    if start_date:
        query += " AND due_date >= ?"
        params.append(start_date)
    if end_date:
        query += " AND due_date <= ?"
        params.append(end_date)
    if statuses:
        placeholders = ", ".join(["?"] * len(statuses))
        query += f" AND status IN ({placeholders})"
        params.extend(statuses)
        
    query += " ORDER BY due_date ASC, due_time ASC, id ASC"
    
    try:
        with _get_conn(db_path) as conn:
            cursor = conn.execute(query, tuple(params))
            return [dict(r) for r in cursor.fetchall()]
    except Exception as e:
        logger.error(f"Error listing instances for user {user_id}: {e}")
        return []


def set_instance_status(
    instance_id: int,
    status: str,
    note: str = "",
    recorded_by: str = "user",
    completed_at: Optional[str] = None,
    skip_reason: str = "",
    db_path: Optional[str] = None
) -> bool:
    """Updates the status and metadata of a commitment instance."""
    try:
        with _get_conn(db_path) as conn:
            cursor = conn.execute('''
                UPDATE commitment_instances
                SET status = ?, note = ?, recorded_by = ?, completed_at = ?, skip_reason = ?
                WHERE id = ?
            ''', (status, note, recorded_by, completed_at, skip_reason, instance_id))
            conn.commit()
            return cursor.rowcount > 0
    except Exception as e:
        logger.error(f"Error setting instance status for {instance_id}: {e}")
        return False


def mark_instance_notified(instance_id: int, db_path: Optional[str] = None) -> bool:
    """Sets notified_at to CURRENT_TIMESTAMP and increments reminder_count."""
    try:
        with _get_conn(db_path) as conn:
            cursor = conn.execute('''
                UPDATE commitment_instances
                SET notified_at = CURRENT_TIMESTAMP, reminder_count = reminder_count + 1
                WHERE id = ?
            ''', (instance_id,))
            conn.commit()
            return cursor.rowcount > 0
    except Exception as e:
        logger.error(f"Error marking instance notified {instance_id}: {e}")
        return False


# ─────────────────────────────────────────────────────────────
# 3. Accountability Events CRUD
# ─────────────────────────────────────────────────────────────

def insert_events(user_id: int, events: List[Dict[str, Any]], db_path: Optional[str] = None) -> int:
    """
    Inserts events into accountability_events using INSERT OR IGNORE on dedupe_key.
    Returns the number of new events inserted.
    """
    if not events:
        return 0
    inserted_count = 0
    try:
        with _get_conn(db_path) as conn:
            for ev in events:
                event_type = ev.get("event_type", "")
                severity = ev.get("severity", 2)
                subject_type = ev.get("subject_type", "")
                subject_id = ev.get("subject_id")
                payload = ev.get("payload", {})
                payload_json = json.dumps(payload) if isinstance(payload, dict) else str(payload)
                dedupe_key = ev.get("dedupe_key", f"{event_type}:{subject_id}:{date.today().isoformat()}")
                
                cursor = conn.execute('''
                    INSERT OR IGNORE INTO accountability_events (
                        user_id, event_type, severity, subject_type, subject_id,
                        payload_json, dedupe_key, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 'new')
                ''', (user_id, event_type, severity, subject_type, subject_id, payload_json, dedupe_key))
                if cursor.rowcount > 0:
                    inserted_count += 1
            conn.commit()
    except Exception as e:
        logger.error(f"Error inserting accountability events for user {user_id}: {e}")
    return inserted_count


def list_events(user_id: int, status: Optional[str] = "new", limit: int = 20, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Retrieves events for a user, optionally filtered by status."""
    try:
        with _get_conn(db_path) as conn:
            if status:
                cursor = conn.execute(
                    "SELECT * FROM accountability_events WHERE user_id = ? AND status = ? ORDER BY severity ASC, id DESC LIMIT ?",
                    (user_id, status, limit)
                )
            else:
                cursor = conn.execute(
                    "SELECT * FROM accountability_events WHERE user_id = ? ORDER BY id DESC LIMIT ?",
                    (user_id, limit)
                )
            return [dict(r) for r in cursor.fetchall()]
    except Exception as e:
        logger.error(f"Error listing accountability events for user {user_id}: {e}")
        return []


def set_events_status(event_ids: List[int], status: str, db_path: Optional[str] = None) -> None:
    """Updates the status of multiple events (e.g. to 'handled' or 'suppressed')."""
    if not event_ids:
        return
    placeholders = ", ".join(["?"] * len(event_ids))
    try:
        with _get_conn(db_path) as conn:
            conn.execute(
                f"UPDATE accountability_events SET status = ?, handled_at = CURRENT_TIMESTAMP WHERE id IN ({placeholders})",
                (status, *event_ids)
            )
            conn.commit()
    except Exception as e:
        logger.error(f"Error updating event statuses: {e}")


def count_dispatched_today(user_id: int, db_path: Optional[str] = None) -> int:
    """
    Counts how many proactive events and interventions were dispatched today (IST date)
    across both accountability_events and proactive_interventions tables for unified rate limiting.
    """
    try:
        from app.utils.tz import today_ist
        today_str = today_ist().isoformat()
        with _get_conn(db_path) as conn:
            # 1. Handled accountability events
            cursor = conn.execute('''
                SELECT COUNT(*) FROM accountability_events
                WHERE user_id = ? AND status = 'handled'
                AND (date(handled_at, '+5 hours 30 minutes') = ? OR dedupe_key LIKE ?)
            ''', (user_id, today_str, f"%:{today_str}"))
            acc_count = cursor.fetchone()[0] or 0

            # 2. Logged proactive interventions (if table exists)
            pro_count = 0
            try:
                cursor2 = conn.execute('''
                    SELECT COUNT(*) FROM proactive_interventions
                    WHERE user_id = ? AND (triggered_date = ? OR date(created_at, '+5 hours 30 minutes') = ?)
                ''', (user_id, today_str, today_str))
                pro_count = cursor2.fetchone()[0] or 0
            except Exception:
                pass

            return acc_count + pro_count
    except Exception as e:
        logger.error(f"Error counting dispatched events for user {user_id}: {e}")
        return 0

get_dispatched_push_count = count_dispatched_today


def get_last_dispatched_at(user_id: int, db_path: Optional[str] = None) -> Optional[str]:
    """Retrieves the timestamp of the most recent proactive event/intervention dispatched to user."""
    try:
        with _get_conn(db_path) as conn:
            cursor = conn.execute('''
                SELECT handled_at FROM accountability_events
                WHERE user_id = ? AND status = 'handled' AND handled_at IS NOT NULL
                ORDER BY handled_at DESC LIMIT 1
            ''', (user_id,))
            row1 = cursor.fetchone()
            t1 = row1[0] if row1 else None

            t2 = None
            try:
                cursor2 = conn.execute('''
                    SELECT created_at FROM proactive_interventions
                    WHERE user_id = ? AND created_at IS NOT NULL
                    ORDER BY created_at DESC LIMIT 1
                ''', (user_id,))
                row2 = cursor2.fetchone()
                t2 = row2[0] if row2 else None
            except Exception:
                pass

            if t1 and t2:
                return max(t1, t2)
            return t1 or t2
    except Exception as e:
        logger.error(f"Error getting last dispatched time for user {user_id}: {e}")
        return None


def get_last_user_message_at(user_id: int, db_path: Optional[str] = None, exclude_turn_id: Optional[str] = None) -> Optional[str]:
    """Retrieves the timestamp of the user's most recent chat message (role='user')."""
    try:
        with _get_conn(db_path) as conn:
            cursor = conn.execute('''
                SELECT cm.created_at FROM chat_messages cm
                JOIN chat_sessions cs ON cs.session_hash = cm.session_hash
                WHERE cs.user_id = ? AND cm.role = 'user'
                  AND (? IS NULL OR cm.turn_id IS NULL OR cm.turn_id != ?)
                ORDER BY cm.id DESC LIMIT 1
            ''', (user_id, exclude_turn_id, exclude_turn_id))
            row = cursor.fetchone()
            return row[0] if row else None
    except Exception as e:
        logger.error(f"Error getting last user message time for user {user_id}: {e}")
        return None

import sqlite3
import json
from typing import Dict, List, Any, Optional
from datetime import datetime
from contextlib import closing
from app.config.paths import DB_PATH
from app.utils.logger import get_logger

logger = get_logger(__name__)

class TaskService:
    def __init__(self, db_path=DB_PATH):
        self.db_path = db_path

    def create_reminder(self, user_id, title, schedule_time, description='', cron_expression='', context='', action_key=None):
        if not cron_expression:
            task_id = self.create_task(user_id, title, schedule_time, description, '', context, action_key)
            task = next(task for task in self.get_tasks(user_id) if task['id'] == task_id)
            return {'task_id': task_id, **{field: task[field] for field in ('title', 'schedule_time', 'description', 'cron_expression')}}
        from app.accountability.schedule import recurring_schedule
        from app.accountability import store
        from app.utils.tz import parse_timestamp
        if not isinstance(title, str) or not title.strip():
            raise ValueError('A reminder needs a title.')
        try:
            start = parse_timestamp(schedule_time)
            if 'T' not in schedule_time and ' ' not in schedule_time:
                raise ValueError()
        except (ValueError, TypeError):
            raise ValueError('A recurring reminder needs a full starting date and time.') from None
        schedule, clock = recurring_schedule(cron_expression)
        schedule['cron_expression'] = cron_expression
        # The recurrence time is authoritative, not a competing one-time task record.
        commitment_id = store.create_commitment(user_id, title.strip(), description or context or '', kind='habit',
                                               source='user', schedule_json=json.dumps(schedule), time_of_day=clock,
                                               start_date=start.date().isoformat(), db_path=self.db_path, action_key=action_key)
        saved = store.get_commitment(commitment_id, db_path=self.db_path)
        return {'commitment_id': commitment_id, 'title': saved['title'], 'description': saved['description'],
                'schedule_time': saved['start_date'] + ' ' + saved['time_of_day'] + ':00', 'cron_expression': json.loads(saved['schedule_json']).get('cron_expression', cron_expression)}

    def get_tasks(self, user_id: int) -> List[Dict[str, Any]]:
        tasks = []
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(
                    "SELECT * FROM scheduled_tasks WHERE user_id = ? ORDER BY schedule_time ASC", 
                    (user_id,)
                )
                for row in cursor:
                    tasks.append(dict(row))
        except Exception as e:
            logger.error(f"Error retrieving tasks for user {user_id}: {e}")
        return tasks

    def create_task(self, user_id: int, title: str, schedule_time: str, description: str = "", cron_expression: str = "", context: str = "", action_key: Optional[str] = None) -> int:
        if not isinstance(title, str) or not title.strip():
            raise ValueError("A reminder needs a title.")
        try:
            scheduled = datetime.fromisoformat(schedule_time)
            if scheduled.tzinfo is not None:
                from app.utils.tz import IST
                scheduled = scheduled.astimezone(IST).replace(tzinfo=None)
            if "T" not in schedule_time and " " not in schedule_time:
                raise ValueError()
        except (ValueError, TypeError):
            raise ValueError("A reminder needs a full date and time.") from None
        if cron_expression:
            raise ValueError("Recurring reminders need commitment setup; this path supports one-time reminders only.")
        schedule_time = scheduled.strftime("%Y-%m-%d %H:%M:%S")
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if action_key:
                existing = conn.execute("SELECT id FROM scheduled_tasks WHERE user_id = ? AND action_key = ?", (user_id, action_key)).fetchone()
                if existing:
                    return existing[0]
            cursor = conn.execute('''
                INSERT INTO scheduled_tasks (user_id, title, description, schedule_time, cron_expression, context, action_key, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ''', (user_id, title.strip(), description or "", schedule_time, "", context or "", action_key))
            return cursor.lastrowid

    def update_task_status(self, task_id: int, is_completed: int):
        if is_completed not in (0, 1):
            raise ValueError('Completion must be 0 or 1.')
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            updated = conn.execute('UPDATE scheduled_tasks SET is_completed=?,status=? WHERE id=?',
                                   (is_completed, 'done' if is_completed else 'pending', task_id))
            if not updated.rowcount:
                raise LookupError('Reminder not found.')

    def respond_checkin(self, message_id: int, action: str, user_id: int, new_schedule_time=None):
        """Save the owner's button response and reminder state together, without AI inference."""
        states = {'Yes, completed': ('done', 1), 'Not yet': ('awaiting_confirmation', 0), 'Skip for today': ('skipped', 0), 'Postpone': ('pending', 0)}
        if action not in states:
            raise ValueError('Choose completed, not yet, or skip. Postponing needs a new date and time.')
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('''SELECT m.task_proposal,m.task_status FROM chat_messages m
                JOIN chat_sessions s ON s.session_hash=m.session_hash WHERE m.id=? AND s.user_id=?''',
                (message_id, user_id)).fetchone()
            if not row:
                raise LookupError('Reminder message not found.')
            proposal = json.loads(row[0] or '{}')
            task_id = proposal.get('task_id')
            if not isinstance(task_id, int) or isinstance(task_id, bool):
                raise ValueError('This message has no saved reminder to update.')
            if row[1] != 'pending_checkin':
                # Retrying a successful click must never replace its earlier decision.
                return {'status': 'ok', 'task_status': row[1]}
            task_status, completed = states[action]
            updated = conn.execute('UPDATE scheduled_tasks SET status=?,is_completed=? WHERE id=? AND user_id=?',
                                   (task_status, completed, task_id, user_id))
            if not updated.rowcount:
                raise LookupError('Saved reminder not found.')
            if action == 'Postpone':
                self.postpone_task(task_id, '', new_schedule_time, conn=conn)
            conn.execute("UPDATE chat_messages SET task_status='responded' WHERE id=?", (message_id,))
            return {'status': 'ok', 'task_status': 'responded', 'reminder_status': task_status}

    def save_reminder_message(self, task, session_hash, content, proposal):
        """One durable in-app reminder, reused while push delivery retries."""
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('SELECT reminder_message_id,is_completed FROM scheduled_tasks WHERE id=?', (task['id'],)).fetchone()
            if not row or row[1]:
                return None
            if row[0]:
                existing = conn.execute('SELECT content FROM chat_messages WHERE id=?', (row[0],)).fetchone()
                if existing:
                    return existing[0]
            conn.execute("INSERT INTO chat_sessions(session_hash,user_id,title) VALUES (?,?,'Home Base') ON CONFLICT(session_hash) DO NOTHING", (session_hash, task['user_id']))
            owner = conn.execute('SELECT user_id FROM chat_sessions WHERE session_hash=?', (session_hash,)).fetchone()
            if owner[0] != task['user_id']:
                raise ValueError('Reminder session belongs to a different user')
            cursor = conn.execute("INSERT INTO chat_messages(session_hash,role,content,task_proposal,task_status,message_kind,proactive_type) VALUES (?,'ai',?,?,'pending_checkin','proactive','scheduled_reminder')", (session_hash, content, json.dumps(proposal)))
            conn.execute('UPDATE scheduled_tasks SET reminder_message_id=? WHERE id=?', (cursor.lastrowid, task['id']))
            return content

    def mark_notified(self, task_id: int):
        """Sets notified_at = CURRENT_TIMESTAMP and status = 'awaiting_confirmation', leaves is_completed = 0 (Fix D4)."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    "UPDATE scheduled_tasks SET notified_at = CURRENT_TIMESTAMP, status = 'awaiting_confirmation' WHERE id = ?",
                    (task_id,)
                )
                conn.commit()
        except Exception as e:
            logger.error(f"Error marking task {task_id} as notified: {e}")

    def postpone_task(self, task_id: int, reason: str, new_schedule_time: str, conn=None):
        from app.utils.tz import parse_timestamp, now_ist_naive
        try:
            scheduled = parse_timestamp(new_schedule_time).replace(tzinfo=None)
            if scheduled <= now_ist_naive() or ('T' not in new_schedule_time and ' ' not in new_schedule_time):
                raise ValueError()
        except (ValueError, TypeError, AttributeError):
            raise ValueError('Choose a new date and time in the future, in India time.') from None
        if conn is None:
            with closing(sqlite3.connect(self.db_path)) as opened, opened:
                return self.postpone_task(task_id,reason,new_schedule_time,conn=opened)
        updated = conn.execute("""UPDATE scheduled_tasks SET schedule_time=?,postpone_count=postpone_count+1,blockers=?,
            notified_at=NULL,reminder_message_id=NULL,status='pending',is_completed=0 WHERE id=?""",
            (scheduled.strftime('%Y-%m-%d %H:%M:%S'),reason,task_id))
        if not updated.rowcount:
            raise LookupError('Reminder not found.')

    def get_due_tasks(self) -> List[Dict[str, Any]]:
        # Used by background scheduler to find tasks that need to be processed
        tasks = []
        try:
            from app.utils.temporal_context import get_ist_now
            now_str = get_ist_now().strftime("%Y-%m-%d %H:%M:%S")
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                # Select tasks whose schedule_time is <= now (IST), not completed, and not yet notified
                cursor = conn.execute(
                    "SELECT * FROM scheduled_tasks WHERE schedule_time <= ? AND is_completed = 0 AND status != 'skipped' AND (notified_at IS NULL OR status = 'pending')",
                    (now_str,)
                )
                for row in cursor:
                    tasks.append(dict(row))
        except Exception as e:
            logger.error(f"Error getting due tasks: {e}")
        return tasks

    def add_push_subscription(self, user_id: int, subscription_info: dict):
        endpoint = (subscription_info or {}).get("endpoint")
        if not endpoint:
            logger.warning(f"Rejected push subscription without endpoint for user {user_id}")
            return
        try:
            sub_json = json.dumps(subscription_info)
            with sqlite3.connect(self.db_path) as conn:
                conn.execute('''
                    INSERT INTO push_subscriptions (user_id, subscription_info, endpoint, created_at)
                    VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(user_id, endpoint) DO UPDATE SET
                        subscription_info = excluded.subscription_info,
                        created_at = CURRENT_TIMESTAMP
                ''', (user_id, sub_json, endpoint))
                conn.commit()
        except Exception as e:
            logger.error(f"Error saving push subscription for user {user_id}: {e}")

    def remove_push_subscription(self, user_id: int, endpoint: str) -> None:
        """Deletes a subscription that the push service reported as gone (HTTP 404/410)."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    "DELETE FROM push_subscriptions WHERE user_id = ? AND endpoint = ?",
                    (user_id, endpoint)
                )
                conn.commit()
        except Exception as e:
            logger.error(f"Error removing push subscription for user {user_id}: {e}")

    def get_push_subscriptions(self, user_id: int) -> List[dict]:
        subs = []
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(
                    "SELECT subscription_info FROM push_subscriptions WHERE user_id = ?",
                    (user_id,)
                )
                for row in cursor:
                    subs.append(json.loads(row["subscription_info"]))
        except Exception as e:
            logger.error(f"Error retrieving push subscriptions for user {user_id}: {e}")
        return subs

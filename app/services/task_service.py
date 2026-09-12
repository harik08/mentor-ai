import sqlite3
import json
from typing import Dict, List, Any, Optional
from datetime import datetime
from app.utils.logger import get_logger

logger = get_logger(__name__)

class TaskService:
    def __init__(self, db_path="app/db/memories.db"):
        self.db_path = db_path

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

    def create_task(self, user_id: int, title: str, schedule_time: str, description: str = "", cron_expression: str = "", context: str = "") -> int:
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.execute('''
                    INSERT INTO scheduled_tasks (user_id, title, description, schedule_time, cron_expression, context, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ''', (user_id, title, description, schedule_time, cron_expression, context))
                conn.commit()
                return cursor.lastrowid
        except Exception as e:
            logger.error(f"Error creating task for user {user_id}: {e}")
            return -1

    def update_task_status(self, task_id: int, is_completed: int):
        try:
            with sqlite3.connect(self.db_path) as conn:
                status_val = "done" if is_completed == 1 else "pending"
                conn.execute(
                    "UPDATE scheduled_tasks SET is_completed = ?, status = ? WHERE id = ?",
                    (is_completed, status_val, task_id)
                )
                conn.commit()
        except Exception as e:
            logger.error(f"Error updating task {task_id}: {e}")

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

    def postpone_task(self, task_id: int, reason: str, new_schedule_time: str):
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    "UPDATE scheduled_tasks SET schedule_time = ?, postpone_count = postpone_count + 1, blockers = ?, notified_at = NULL, status = 'pending' WHERE id = ?",
                    (new_schedule_time, reason, task_id)
                )
                conn.commit()
        except Exception as e:
            logger.error(f"Error postponing task {task_id}: {e}")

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
                    "SELECT * FROM scheduled_tasks WHERE schedule_time <= ? AND is_completed = 0 AND (notified_at IS NULL OR status = 'pending')",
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

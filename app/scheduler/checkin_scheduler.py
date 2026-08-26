"""
app/scheduler/checkin_scheduler.py — Background scheduler for daily accountability check-in nudges.
Evaluates users periodically and triggers morning/midday/evening checkin nudges based on focus profile sleep/wake schedule.
"""
import asyncio
from datetime import datetime
from typing import Optional
from app.utils.logger import get_logger
from app.utils.tz import now_ist, today_ist
from app.memory.memory_manager import MemoryManager
from app.services.checkin_service import checkin_service

logger = get_logger(__name__)


async def check_and_trigger_nudges(memory_manager: MemoryManager):
    """Check active users and deliver checkin nudges if schedule window matches."""
    now = now_ist()
    curr_time_str = now.strftime("%H:%M")
    curr_date_str = today_ist().isoformat()

    try:
        with memory_manager._get_connection() as conn:
            # Find users with life audit profiles or active commitments
            users = conn.execute(
                "SELECT DISTINCT user_id FROM user_life_audit UNION SELECT DISTINCT user_id FROM commitments WHERE is_active = 1"
            ).fetchall()

            for (user_id,) in users:
                audit = conn.execute(
                    "SELECT sleep_bedtime, sleep_waketime FROM user_life_audit WHERE user_id = ?",
                    (user_id,)
                ).fetchone()

                waketime = audit[1] if audit and audit[1] else "07:30"
                bedtime = audit[0] if audit and audit[0] else "23:30"

                # Check if already checked in today
                existing = conn.execute(
                    "SELECT checkin_type FROM daily_checkins WHERE user_id = ? AND date = ?",
                    (user_id, curr_date_str)
                ).fetchall()
                completed_types = {r[0] for r in existing}

                # Morning nudge: match wake time
                if "morning" not in completed_types and curr_time_str == waketime:
                    _ensure_nudge(conn, user_id, curr_date_str, "morning", waketime)

                # Midday nudge: 13:00
                if "midday" not in completed_types and curr_time_str == "13:00":
                    _ensure_nudge(conn, user_id, curr_date_str, "midday", "13:00")

                # Evening closeout nudge: 1 hour before bedtime
                try:
                    bed_h, bed_m = map(int, bedtime.split(":"))
                    closeout_h = (bed_h - 1) % 24
                    closeout_time_str = f"{closeout_h:02d}:{bed_m:02d}"
                except Exception:
                    closeout_time_str = "22:30"

                if "evening" not in completed_types and curr_time_str == closeout_time_str:
                    _ensure_nudge(conn, user_id, curr_date_str, "evening", closeout_time_str)

    except Exception as e:
        logger.error(f"Error in checkin nudge scheduler: {e}", exc_info=True)


def _ensure_nudge(conn, user_id: int, date_str: str, nudge_type: str, sched_time: str):
    """Insert nudge if not already logged today."""
    row = conn.execute(
        "SELECT id FROM checkin_nudges WHERE user_id = ? AND date = ? AND nudge_type = ?",
        (user_id, date_str, nudge_type)
    ).fetchone()
    if not row:
        conn.execute('''
            INSERT INTO checkin_nudges (user_id, date, nudge_type, scheduled_time, delivered_at, status)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP, 'delivered')
        ''', (user_id, date_str, nudge_type, sched_time))
        logger.info(f"Delivered {nudge_type} check-in nudge to user {user_id}")


async def checkin_scheduler_loop(memory_manager: MemoryManager, interval_seconds: int = 60):
    """Infinite loop running checkin scheduler."""
    logger.info("Daily check-in scheduler loop running.")
    while True:
        try:
            await check_and_trigger_nudges(memory_manager)
        except Exception as e:
            logger.error(f"Unexpected error in checkin scheduler loop: {e}", exc_info=True)
        await asyncio.sleep(interval_seconds)


def start_checkin_scheduler(memory_manager: MemoryManager) -> asyncio.Task:
    """Start background asyncio task for checkin scheduler."""
    task = asyncio.create_task(checkin_scheduler_loop(memory_manager))
    return task

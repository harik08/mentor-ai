"""
app/services/notification_service.py — single dispatch point for all Web Push.
Every scheduler must route through send_push(); no module may call webpush() directly.
"""
import json
import asyncio
import sqlite3
from contextlib import closing
from typing import Optional
from datetime import datetime, time

from pywebpush import webpush, WebPushException

from app.config.settings import settings
from app.services.task_service import TaskService
from app.memory.memory_manager import MemoryManager
from app.utils.tz import now_ist, to_ist
from app.utils.logger import get_logger

logger = get_logger(__name__)

# Persisted suppression window: identical (user_id, tag) within this many seconds is dropped.
_DEDUPE_WINDOW_SECONDS = 900


def is_quiet_hours(now: Optional[datetime] = None, user_id: Optional[int] = None, memory_manager: Optional[object] = None) -> bool:
    """True when `now` falls inside quiet hours (per-user or global settings)."""
    if now is None:
        now = now_ist()
    now = to_ist(now)
    quiet_str = None
    if user_id is not None and memory_manager is not None and hasattr(memory_manager, "get_user_notification_prefs"):
        try:
            prefs = memory_manager.get_user_notification_prefs(user_id)
            quiet_str = f"{prefs.get('quiet_start', '22:00')}-{prefs.get('quiet_end', '08:00')}"
        except Exception:
            return True
    if not quiet_str:
        raw_quiet = getattr(settings, "ACC_QUIET_HOURS", "22:00-08:00")
        if isinstance(raw_quiet, (list, tuple)) and len(raw_quiet) == 2:
            quiet_str = f"{raw_quiet[0]}-{raw_quiet[1]}"
        else:
            quiet_str = str(raw_quiet)
    try:
        start_str, end_str = quiet_str.split("-")
        sh, sm = map(int, start_str.split(":"))
        eh, em = map(int, end_str.split(":"))
        start_t, end_t, curr_t = time(sh, sm), time(eh, em), now.time()
        if start_t > end_t:
            return curr_t >= start_t or curr_t < end_t
        return start_t <= curr_t < end_t
    except Exception:
        return True


def proactive_allowed(user_id, memory_manager, now=None) -> bool:
    """Avoid generating unsolicited messages while paused, quiet, or already at quota."""
    now = to_ist(now or now_ist())
    prefs = memory_manager.get_user_notification_prefs(user_id)
    if not settings.ACC_PROACTIVE_ENABLED or not prefs["push_enabled"] or prefs["proactive_paused"] or is_quiet_hours(now, user_id, memory_manager):
        return False
    if not TaskService(db_path=memory_manager.db_path).get_push_subscriptions(user_id):
        return False
    with closing(sqlite3.connect(memory_manager.db_path)) as conn:
        count = conn.execute("SELECT COUNT(*) FROM push_deliveries WHERE user_id = ? AND proactive = 1 AND delivery_day = ? AND status IN ('sent', 'pending')", (user_id, now.date().isoformat())).fetchone()[0]
    return count < min(1, prefs["max_per_day"], settings.ACC_MAX_PROACTIVE_PER_DAY)


def _claim_delivery(user_id, tag, proactive, mm, now, respect_quiet_hours):
    with closing(sqlite3.connect(mm.db_path)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        prefs = mm.get_user_notification_prefs(user_id)
        if not prefs["push_enabled"] or (respect_quiet_hours and is_quiet_hours(now, user_id, mm)):
            return None
        # Failed sends do not consume quota. Ambiguous proactive claims reserve the day;
        # ordinary reminder claims expire after a crashed worker.
        duplicate = conn.execute("SELECT 1 FROM push_deliveries WHERE user_id = ? AND tag = ? AND ((status = 'sent' AND created_at > ?) OR (status = 'pending' AND created_at > ?)) LIMIT 1", (user_id, tag, now.timestamp() - _DEDUPE_WINDOW_SECONDS, now.timestamp() - 300)).fetchone()
        if duplicate:
            return None
        if proactive:
            count = conn.execute("SELECT COUNT(*) FROM push_deliveries WHERE user_id = ? AND proactive = 1 AND delivery_day = ? AND status IN ('sent', 'pending')", (user_id, now.date().isoformat())).fetchone()[0]
            if prefs["proactive_paused"] or not settings.ACC_PROACTIVE_ENABLED or count >= min(1, prefs["max_per_day"], settings.ACC_MAX_PROACTIVE_PER_DAY):
                return None
        cursor = conn.execute("INSERT INTO push_deliveries (user_id, tag, proactive, status, created_at, delivery_day) VALUES (?, ?, ?, 'pending', ?, ?)", (user_id, tag, int(proactive), now.timestamp(), now.date().isoformat()))
        return cursor.lastrowid


async def send_push(
    user_id: int,
    title: str,
    body: str,
    tag: str = "mentor-generic",
    task_service: Optional[TaskService] = None,
    respect_quiet_hours: bool = True,
    url: str = "/",
    memory_manager: Optional[object] = None,
    proactive: bool = False,
) -> int:
    """
    Sends one collapsible push per registered device. Returns the number of devices reached.
    Dead subscriptions (404/410) are pruned automatically.
    """
    svc = task_service or TaskService()
    mm = memory_manager or MemoryManager(db_path=svc.db_path)
    prefs = mm.get_user_notification_prefs(user_id)
    now = to_ist(now_ist())
    if not prefs["push_enabled"]:
        return 0
    if respect_quiet_hours and is_quiet_hours(now, user_id, mm):
        logger.info(f"Push suppressed (quiet hours) user={user_id} tag={tag}")
        return 0
    if proactive and not proactive_allowed(user_id, mm, now):
        return 0
    subs = svc.get_push_subscriptions(user_id)
    if not subs:
        return 0
    claim_id = _claim_delivery(user_id, tag, proactive, mm, now, respect_quiet_hours)
    if claim_id is None:
        return 0

    payload = json.dumps({"title": title, "body": body, "tag": tag, "url": url})
    sent = 0

    def _blocking_send(sub: dict):
        """Report success separately from failed or dead subscriptions."""
        try:
            webpush(
                subscription_info=sub,
                data=payload,
                vapid_private_key=settings.VAPID_PRIVATE_KEY,
                vapid_claims={"sub": settings.VAPID_SUBJECT},
                timeout=10,
            )
            return True, None
        except WebPushException as ex:
            code = getattr(getattr(ex, "response", None), "status_code", None)
            if code in (404, 410):
                return False, sub.get("endpoint")
            logger.debug(f"WebPush failed user={user_id} tag={tag} status={code}")
            return False, None
        except Exception:
            logger.warning(f"WebPush transport failed user={user_id} tag={tag}")
            return False, None

    try:
        for sub in subs:
            success, dead_endpoint = await asyncio.to_thread(_blocking_send, sub)
            if success:
                sent += 1
            if dead_endpoint:
                svc.remove_push_subscription(user_id, dead_endpoint)
    finally:
        # ponytail: provider delivery is not transactional; a crash after acceptance is ambiguous.
        # Keep canceled claims pending until expiry so an in-flight thread cannot be immediately repeated.
        task = asyncio.current_task()
        if sent or not task or not task.cancelling():
            with closing(sqlite3.connect(mm.db_path)) as conn, conn:
                conn.execute("UPDATE push_deliveries SET status = ?, devices_reached = ? WHERE id = ?", ('sent' if sent else 'failed', sent, claim_id))
    logger.info(f"Push dispatched user={user_id} tag={tag} devices={sent}")
    return sent

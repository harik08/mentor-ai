"""
app/services/notification_service.py — single dispatch point for all Web Push.
Every scheduler must route through send_push(); no module may call webpush() directly.
"""
import json
import asyncio
from typing import Optional
from datetime import datetime, time, timedelta

from pywebpush import webpush, WebPushException

from app.config.settings import settings
from app.services.task_service import TaskService
from app.utils.tz import now_ist
from app.utils.logger import get_logger

logger = get_logger(__name__)

# In-process suppression window: identical (user_id, tag) within this many seconds is dropped.
_DEDUPE_WINDOW_SECONDS = 900
_recent: dict[tuple[int, str], datetime] = {}


def is_quiet_hours(now: Optional[datetime] = None, user_id: Optional[int] = None, memory_manager: Optional[object] = None) -> bool:
    """True when `now` falls inside quiet hours (per-user or global settings)."""
    if now is None:
        now = now_ist()
    quiet_str = None
    if user_id is not None and memory_manager is not None and hasattr(memory_manager, "get_user_notification_prefs"):
        try:
            prefs = memory_manager.get_user_notification_prefs(user_id)
            quiet_str = f"{prefs.get('quiet_start', '22:00')}-{prefs.get('quiet_end', '08:00')}"
        except Exception:
            pass
    if not quiet_str:
        raw_quiet = getattr(settings, "ACC_QUIET_HOURS", "22:30-07:00")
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
            return curr_t >= start_t or curr_t <= end_t
        return start_t <= curr_t <= end_t
    except Exception:
        return False


def _is_duplicate(user_id: int, tag: str) -> bool:
    if not tag:
        return False
    key = (user_id, tag)
    last = _recent.get(key)
    now = now_ist()
    if last and (now - last) < timedelta(seconds=_DEDUPE_WINDOW_SECONDS):
        return True
    _recent[key] = now
    return False


async def send_push(
    user_id: int,
    title: str,
    body: str,
    tag: str = "mentor-generic",
    task_service: Optional[TaskService] = None,
    respect_quiet_hours: bool = True,
    url: str = "/",
    memory_manager: Optional[object] = None,
) -> int:
    """
    Sends one collapsible push per registered device. Returns the number of devices reached.
    Dead subscriptions (404/410) are pruned automatically.
    """
    if respect_quiet_hours and is_quiet_hours(user_id=user_id, memory_manager=memory_manager):
        logger.info(f"Push suppressed (quiet hours) user={user_id} tag={tag}")
        return 0
    if _is_duplicate(user_id, tag):
        logger.info(f"Push suppressed (duplicate within window) user={user_id} tag={tag}")
        return 0

    svc = task_service or TaskService()
    subs = svc.get_push_subscriptions(user_id)
    if not subs:
        return 0

    payload = json.dumps({"title": title, "body": body, "tag": tag, "url": url})
    sent = 0

    def _blocking_send(sub: dict) -> Optional[str]:
        """Returns the endpoint string if the subscription is dead, else None."""
        try:
            webpush(
                subscription_info=sub,
                data=payload,
                vapid_private_key=settings.VAPID_PRIVATE_KEY,
                vapid_claims={"sub": settings.VAPID_SUBJECT},
            )
            return None
        except WebPushException as ex:
            code = getattr(getattr(ex, "response", None), "status_code", None)
            if code in (404, 410):
                return sub.get("endpoint")
            logger.debug(f"WebPush failed user={user_id} tag={tag}: {repr(ex)}")
            return None

    for sub in subs:
        dead_endpoint = await asyncio.to_thread(_blocking_send, sub)
        if dead_endpoint:
            svc.remove_push_subscription(user_id, dead_endpoint)
        else:
            sent += 1

    logger.info(f"Push dispatched user={user_id} tag={tag} devices={sent}")
    return sent

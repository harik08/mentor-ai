"""
app/accountability/events.py — Deterministic event detection & deduplication.
Pure detection logic, zero dispatch/network calls.
"""
from typing import List, Dict, Any, Optional
from datetime import datetime, date

from app.config.settings import settings
from app.accountability import store
from app.accountability.models import AccountabilityState
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _detect_repeated_miss(user_id: int, state: AccountabilityState) -> List[Dict[str, Any]]:
    """Detects commitments with repeated misses (>= 3 misses in 7 days). Severity: 1 (critical)."""
    events = []
    for item in state.repeated_failures:
        c_id = item.get("commitment_id")
        events.append({
            "event_type": "repeated_miss",
            "severity": 1,
            "subject_type": "commitment",
            "subject_id": c_id,
            "payload": {
                "title": item.get("title", ""),
                "miss_count": item.get("miss_count", 0),
                "date": state.date
            },
            "dedupe_key": f"repeated_miss:{c_id}:{state.date}"
        })
    return events


def _detect_streak_broken(user_id: int, state: AccountabilityState) -> List[Dict[str, Any]]:
    """Detects broken streaks for missed commitments from yesterday. Severity: 1 (critical)."""
    events = []
    for item in state.missed_yesterday:
        c_id = item.get("commitment_id")
        events.append({
            "event_type": "streak_broken",
            "severity": 1,
            "subject_type": "commitment",
            "subject_id": c_id,
            "payload": {
                "title": item.get("title", ""),
                "date": state.date
            },
            "dedupe_key": f"streak_broken:{c_id}:{state.date}"
        })
    return events


def _detect_goal_stalled(user_id: int, state: AccountabilityState) -> List[Dict[str, Any]]:
    """Detects goals with no activity for >= 7 days. Severity: 1 (critical)."""
    events = []
    for goal in state.stalled_goals:
        g_id = goal.get("id")
        events.append({
            "event_type": "goal_stalled",
            "severity": 1,
            "subject_type": "goal",
            "subject_id": g_id,
            "payload": {
                "title": goal.get("title", ""),
                "last_activity_at": goal.get("last_activity_at") or goal.get("created_at"),
                "date": state.date
            },
            "dedupe_key": f"goal_stalled:{g_id}:{state.date}"
        })
    return events


def _detect_no_checkin(user_id: int, state: AccountabilityState) -> List[Dict[str, Any]]:
    """Detects prolonged user inactivity (>= 24h). Severity: 1 (critical)."""
    events = []
    inactivity_warn_hours = getattr(settings, "ACC_INACTIVITY_WARN_HOURS", 24)
    if state.last_checkin_hours is not None and state.last_checkin_hours >= inactivity_warn_hours:
        events.append({
            "event_type": "no_checkin",
            "severity": 1,
            "subject_type": "user",
            "subject_id": user_id,
            "payload": {
                "last_checkin_hours": state.last_checkin_hours,
                "date": state.date
            },
            "dedupe_key": f"no_checkin:{user_id}:{state.date}"
        })
    return events


def _detect_deadline_approaching(user_id: int, state: AccountabilityState) -> List[Dict[str, Any]]:
    """Detects task deadlines within horizon (<= 3 days). Severity: 2 (normal)."""
    events = []
    for item in state.upcoming_deadlines:
        c_id = item.get("commitment_id")
        events.append({
            "event_type": "deadline_approaching",
            "severity": 2,
            "subject_type": "commitment",
            "subject_id": c_id,
            "payload": {
                "title": item.get("title", ""),
                "deadline_date": item.get("deadline_date", ""),
                "date": state.date
            },
            "dedupe_key": f"deadline_approaching:{c_id}:{state.date}"
        })
    return events


def _detect_overdue_instance(user_id: int, state: AccountabilityState) -> List[Dict[str, Any]]:
    """Detects overdue task instances. Severity: 2 (normal)."""
    events = []
    for inst in state.overdue:
        i_id = inst.get("id")
        events.append({
            "event_type": "overdue_instance",
            "severity": 2,
            "subject_type": "instance",
            "subject_id": i_id,
            "payload": {
                "title": inst.get("title", ""),
                "due_date": inst.get("due_date", ""),
                "date": state.date
            },
            "dedupe_key": f"overdue_instance:{i_id}:{state.date}"
        })
    return events


def _detect_due_today(user_id: int, state: AccountabilityState) -> List[Dict[str, Any]]:
    """Detects pending instances due today. Severity: 3 (info)."""
    events = []
    for inst in state.due_today:
        i_id = inst.get("id")
        events.append({
            "event_type": "due_today",
            "severity": 3,
            "subject_type": "instance",
            "subject_id": i_id,
            "payload": {
                "title": inst.get("title", ""),
                "due_time": inst.get("due_time", ""),
                "date": state.date
            },
            "dedupe_key": f"due_today:{i_id}:{state.date}"
        })
    return events


def _detect_streak_milestones(user_id: int, state: AccountabilityState) -> List[Dict[str, Any]]:
    """Detects streak milestones (e.g. 3, 7, 14, 21, 30, 50, 100 days). Severity: 3 (info)."""
    events = []
    milestones = {3, 7, 14, 21, 30, 50, 100}
    for item in state.streaks:
        c_id = item.get("commitment_id")
        streak = item.get("current_streak", 0)
        if streak in milestones:
            events.append({
                "event_type": "streak_milestone",
                "severity": 3,
                "subject_type": "commitment",
                "subject_id": c_id,
                "payload": {
                    "title": item.get("title", ""),
                    "current_streak": streak,
                    "date": state.date
                },
                "dedupe_key": f"streak_milestone:{c_id}:{streak}:{state.date}"
            })
    return events


def detect_events(user_id: int, state: AccountabilityState) -> List[Dict[str, Any]]:
    """
    Runs all detector functions against the current AccountabilityState and returns
    a list of event dictionaries ready for deduplication and persistence.
    """
    events = []
    events.extend(_detect_repeated_miss(user_id, state))
    events.extend(_detect_streak_broken(user_id, state))
    events.extend(_detect_goal_stalled(user_id, state))
    events.extend(_detect_no_checkin(user_id, state))
    events.extend(_detect_deadline_approaching(user_id, state))
    events.extend(_detect_overdue_instance(user_id, state))
    events.extend(_detect_due_today(user_id, state))
    events.extend(_detect_streak_milestones(user_id, state))
    return events


def persist_events(
    user_id: int,
    events: List[Dict[str, Any]],
    db_path: Optional[str] = None
) -> int:
    """
    Persists detected events to accountability_events table using INSERT OR IGNORE.
    Returns the count of newly inserted events (excludes already-persisted/deduped events).
    """
    if not events:
        return 0
    new_count = store.insert_events(user_id=user_id, events=events, db_path=db_path)
    logger.info(f"Persisted events for user {user_id}: {new_count} new, {len(events) - new_count} deduped.")
    return new_count

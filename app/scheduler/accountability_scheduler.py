"""
app/scheduler/accountability_scheduler.py — Autonomous Accountability & Proactive Mentoring Scheduler.
Runs every 300 seconds per user:
  1. Materializes daily instances
  2. Closes expired instances past 02:00 rollover
  3. Computes deterministic state
  4. Detects & persists deduplicated events
  5. Dispatches notifications under rate limits and quiet hours
"""
import asyncio
import json
import sqlite3
from typing import Optional, List, Dict, Any
from datetime import datetime, time

from app.services.notification_service import send_push, is_quiet_hours
send_push_notification = send_push

from app.config.settings import settings
from app.accountability import store, tracker, engine, events
from app.accountability.context_packet import build_state_packet
from app.memory.memory_manager import MemoryManager
from app.services.task_service import TaskService
from app.services.router import llm_router
from app.utils.logger import get_logger

from app.utils.tz import now_ist_naive

logger = get_logger(__name__)

CHECK_INTERVAL_SECONDS = 300  # 5 minutes
async def dispatch_events(
    user_id: int,
    detected_events: List[Dict[str, Any]],
    state: Dict[str, Any],
    memory_manager: MemoryManager,
    task_service: TaskService,
    db_path: Optional[str] = None
):
    """
    Dispatches notifications for pending accountability events based on severity rating:
    - Severity 3: Templated push only (no LLM call)
    - Severity 2: Templated push only (no LLM call)
    - Severity 1: LLM call with state packet + event only
    Respects quiet hours and max 3 pushes per day limit.
    """
    if not detected_events:
        return

    # Ensure events have database IDs
    db_events = store.list_events(user_id, status="new", db_path=db_path)
    db_id_map = {e.get("dedupe_key"): e.get("id") for e in db_events if e.get("dedupe_key")}
    
    hydrated_events = []
    for ev in detected_events:
        ev_copy = dict(ev)
        ev_id = ev_copy.get("id") or db_id_map.get(ev_copy.get("dedupe_key"))
        if ev_id:
            ev_copy["id"] = ev_id
            hydrated_events.append(ev_copy)
        # If not found in db_events (status="new"), this event was already handled or suppressed!

    if not hydrated_events:
        return

    now = now_ist_naive()
    if is_quiet_hours(now):
        logger.info("Quiet hours active. Skipping push notifications.")
        suppressed_ids = [ev.get("id") for ev in hydrated_events if ev.get("id")]
        if suppressed_ids:
            store.set_events_status(suppressed_ids, "suppressed", db_path=db_path)
        return

    dispatched_today = store.get_dispatched_push_count(user_id, db_path=db_path)
    max_daily = getattr(settings, "ACC_MAX_PROACTIVE_PER_DAY", getattr(settings, "MAX_DAILY_PUSH_NOTIFICATIONS", 3))
    if dispatched_today >= max_daily:
        logger.info(f"Daily push limit reached ({dispatched_today}/{max_daily}). Skipping push notifications.")
        suppressed_ids = [ev.get("id") for ev in hydrated_events if ev.get("id")]
        if suppressed_ids:
            store.set_events_status(suppressed_ids, "suppressed", db_path=db_path)
        return

    # Enforce minimum cooldown between proactive dispatches (3 hours)
    last_dispatched = store.get_last_dispatched_at(user_id, db_path=db_path)
    if last_dispatched:
        try:
            if isinstance(last_dispatched, str):
                dt_str = last_dispatched.replace("Z", "").replace(" ", "T")
                last_dt = datetime.fromisoformat(dt_str)
            else:
                last_dt = last_dispatched
            hours_since = (now - last_dt).total_seconds() / 3600.0
            if hours_since < 3.0:
                logger.info(f"Proactive cooldown active ({hours_since:.1f}h < 3.0h). Skipping.")
                return
        except Exception as cd_err:
            logger.debug(f"Cooldown parse check error: {cd_err}")

    session = memory_manager.get_current_session(user_id)
    session_hash = session["session_hash"] if session else "default"
    packet = build_state_packet(user_id, state)

    handled_ids = []
    suppressed_ids = []

    for ev in hydrated_events:
        ev_id = ev.get("id")
        if dispatched_today >= max_daily:
            if ev_id:
                suppressed_ids.append(ev_id)
            continue
        ev_type = ev.get("event_type")
        severity = ev.get("severity", 3)
        payload = ev.get("payload", {})
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except Exception:
                payload = {}

        try:
            if severity == 3:
                # Severity 3: Templated push only (no LLM call)
                title = f"Mentor AI: {ev_type.replace('_', ' ').title()}"
                body = f"Scheduled reminder: {payload.get('title', 'Action item due today')}."
                await send_push_notification(user_id, title, body, tag=ev_type, task_service=task_service)
                handled_ids.append(ev_id)
                dispatched_today += 1
                
            elif severity == 2:
                # Severity 2: Templated push only (no LLM call)
                title = "Accountability Check"
                if ev_type == "deadline_approaching":
                    body = f"Deadline approaching: '{payload.get('title')}' is due on {payload.get('deadline_date')}."
                elif ev_type == "overdue_instance":
                    body = f"Overdue task: '{payload.get('title')}' from {payload.get('due_date')} is still pending."
                else:
                    body = f"Check-in on '{payload.get('title')}'."
                await send_push_notification(user_id, title, body, tag=ev_type, task_service=task_service)
                handled_ids.append(ev_id)
                dispatched_today += 1
                
            elif severity == 1:
                # Severity 1: Call LLM with state packet + event only (No full chat history!)
                system_prompt = (
                    "You are an authentic, direct personal mentor. Address the user directly about the critical accountability event below.\n"
                    "Name one specific item. One question. Under 4 sentences. Include the deadline 'You have until 11:59 PM.' if applicable. "
                    "Zero greetings. Zero pleasantries.\n\n"
                    f"{packet}\n\n"
                    f"CRITICAL EVENT: {ev_type}\n"
                    f"EVENT DETAILS: {json.dumps(payload)}"
                )
                
                ai_message = await llm_router.get_response(
                    user_message="Proactive accountability check.",
                    system_prompt=system_prompt,
                    chat_history=[]
                )
                
                if ai_message:
                    memory_manager.add_chat_message(
                        session_hash, "ai", ai_message, message_kind="proactive", proactive_type=ev_type
                    )
                    await send_push_notification(user_id, "Mentor Accountability Alert", ai_message, tag=ev_type, task_service=task_service)
                    handled_ids.append(ev_id)
                    dispatched_today += 1
                    
        except Exception as e:
            logger.error(f"Error dispatching event {ev_id} ({ev_type}) for user {user_id}: {e}")
            suppressed_ids.append(ev_id)
            
    if handled_ids:
        store.set_events_status(handled_ids, "handled", db_path=db_path)
    if suppressed_ids:
        store.set_events_status(suppressed_ids, "suppressed", db_path=db_path)


async def process_accountability_tick(
    user_id: int = 12345,
    memory_manager: Optional[MemoryManager] = None,
    task_service: Optional[TaskService] = None,
    db_path: Optional[str] = None
):
    """Executes a single tick of the 5-step accountability cycle for a user."""
    if memory_manager is None:
        memory_manager = MemoryManager(db_path=db_path) if db_path else MemoryManager()
    if task_service is None:
        task_service = TaskService(db_path=db_path) if db_path else TaskService()
        
    now = now_ist_naive()
    active_day = tracker.accountability_day(now)
    
    # Step 1: Materialize today's instances
    tracker.materialize_day(user_id, active_day, db_path=db_path)
    
    # Step 2: Close expired instances (past 02:00 rollover)
    tracker.close_expired_instances(user_id, now, db_path=db_path)
    
    # Step 3: Compute state
    state = engine.compute_state(user_id, now_ist=now, db_path=db_path)
    
    # Step 4: Detect & persist events
    detected = events.detect_events(user_id, state)
    events.persist_events(user_id, detected, db_path=db_path)
    
    # Step 5: Dispatch notifications
    await dispatch_events(user_id, detected, state, memory_manager, task_service, db_path=db_path)


async def run_accountability_scheduler(memory_manager: Optional[MemoryManager] = None):
    """Background loop running the accountability scheduler every CHECK_INTERVAL_SECONDS."""
    logger.info("Background accountability scheduler loop started.")
    task_service = TaskService()
    if memory_manager is None:
        memory_manager = MemoryManager()
        
    while True:
        try:
            # We can process primary user context (e.g. user_id = 12345)
            await process_accountability_tick(user_id=12345, memory_manager=memory_manager, task_service=task_service)
        except asyncio.CancelledError:
            logger.info("Accountability Scheduler cancelled.")
            break
        except Exception as e:
            logger.error(f"Error in accountability scheduler loop: {e}")
            
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)


def start_accountability_scheduler(memory_manager: Optional[MemoryManager] = None) -> asyncio.Task:
    """Registers and starts the background accountability scheduler task."""
    loop = asyncio.get_running_loop()
    return loop.create_task(run_accountability_scheduler(memory_manager))

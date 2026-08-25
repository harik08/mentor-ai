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

from pywebpush import webpush, WebPushException

from app.config.settings import settings
from app.accountability import store, tracker, engine, events
from app.accountability.context_packet import build_state_packet
from app.memory.memory_manager import MemoryManager
from app.services.task_service import TaskService
from app.services.router import llm_router
from app.utils.logger import get_logger

logger = get_logger(__name__)

CHECK_INTERVAL_SECONDS = 300  # 5 minutes


def is_quiet_hours(now: Optional[datetime] = None) -> bool:
    """Checks if current time falls within ACC_QUIET_HOURS (default '22:30-07:00')."""
    if now is None:
        now = datetime.now()
    quiet_str = getattr(settings, "ACC_QUIET_HOURS", "22:30-07:00")
    try:
        start_str, end_str = quiet_str.split("-")
        sh, sm = map(int, start_str.split(":"))
        eh, em = map(int, end_str.split(":"))
        start_time = time(sh, sm)
        end_time = time(eh, em)
        curr_time = now.time()
        
        if start_time > end_time:
            # Over midnight window (e.g. 22:30 to 07:00)
            return curr_time >= start_time or curr_time <= end_time
        else:
            return start_time <= curr_time <= end_time
    except Exception as e:
        logger.warning(f"Error parsing ACC_QUIET_HOURS '{quiet_str}': {e}")
        return False


async def send_push_notification(user_id: int, task_service: TaskService, title: str, body: str, tag: str = ""):
    """Sends web push notification to user's registered subscriptions."""
    subs = task_service.get_push_subscriptions(user_id)
    if not subs:
        return
    payload = json.dumps({"title": title, "body": body, "tag": tag})
    for sub in subs:
        try:
            webpush(
                subscription_info=sub,
                data=payload,
                vapid_private_key=settings.VAPID_PRIVATE_KEY,
                vapid_claims={"sub": settings.VAPID_SUBJECT}
            )
        except WebPushException as ex:
            logger.debug(f"WebPush failed for user {user_id}: {repr(ex)}")
        except Exception as e:
            logger.debug(f"Push send error: {e}")


async def dispatch_events(
    user_id: int,
    detected_events: List[Dict[str, Any]],
    state: engine.AccountabilityState,
    memory_manager: MemoryManager,
    task_service: TaskService,
    db_path: Optional[str] = None
):
    """
    Dispatches notifications based on event severity with rate limits and quiet hours.
    Severity 3 (info) -> Templated push only (No LLM).
    Severity 2 (normal) -> Templated push only (No LLM).
    Severity 1 (critical) -> LLM generated mentor message (packet + event only), writes to main chat + push.
    """
    if not detected_events:
        return
        
    # Get pending new events from database
    persisted = store.list_events(user_id=user_id, status="new", limit=20, db_path=db_path)
    if not persisted:
        return
        
    now = datetime.now()
    quiet = is_quiet_hours(now)
    max_daily = getattr(settings, "ACC_MAX_PROACTIVE_PER_DAY", 3)
    dispatched_today = store.count_dispatched_today(user_id, db_path=db_path)
    
    handled_ids = []
    suppressed_ids = []
    
    session_hash = f"main_chat_{user_id}"
    packet = build_state_packet(user_id, state)
    
    for ev in persisted:
        ev_id = ev["id"]
        ev_type = ev["event_type"]
        severity = ev.get("severity", 2)
        payload = json.loads(ev["payload_json"]) if isinstance(ev["payload_json"], str) else ev.get("payload_json", {})
        
        # Check quiet hours or rate limits
        if quiet or dispatched_today >= max_daily:
            suppressed_ids.append(ev_id)
            continue
            
        try:
            if severity == 3:
                # Severity 3: Templated push only (no LLM call)
                title = f"Mentor AI: {ev_type.replace('_', ' ').title()}"
                body = f"Scheduled reminder: {payload.get('title', 'Action item due today')}."
                await send_push_notification(user_id, task_service, title, body, tag=ev_type)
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
                await send_push_notification(user_id, task_service, title, body, tag=ev_type)
                handled_ids.append(ev_id)
                dispatched_today += 1
                
            elif severity == 1:
                # Severity 1: Call LLM with state packet + event only (No full chat history!)
                system_prompt = (
                    "You are an authentic, direct personal mentor. Address the user directly about the critical accountability event below.\n"
                    "Keep your response concise (2-3 sentences max). Hold them accountable directly without fluff or emojis.\n\n"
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
                    msg_content = f"[{ev_type.upper()}]\n{ai_message}"
                    memory_manager.add_chat_message(session_hash, "assistant", msg_content)
                    await send_push_notification(user_id, task_service, "Mentor Accountability Alert", ai_message, tag=ev_type)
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
        
    now = datetime.now()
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

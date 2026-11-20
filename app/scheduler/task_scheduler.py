import asyncio
import json
import sqlite3
from contextlib import closing
from datetime import timedelta
from app.services.notification_service import send_push, is_quiet_hours
from app.services.task_service import TaskService
from app.memory.memory_manager import MemoryManager
from app.services.router import llm_router
from app.config.settings import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

CHECK_INTERVAL_SECONDS = 60

async def process_due_tasks(task_service: TaskService, memory_manager: MemoryManager):
    tasks = task_service.get_due_tasks()
    if not tasks:
        return
        
    for task in tasks:
        user_id = task["user_id"]
        title = task["title"]
        context = task.get("context", "")
        task_id = task["id"]
        
        if is_quiet_hours(user_id=user_id, memory_manager=memory_manager):
            continue  # Due tasks remain pending until quiet hours end.

        logger.info('Processing due reminder %s for user %s', task_id, user_id)
        
        # Hybrid Architecture: Always send scheduled tasks to the Main Chat
        session_hash = f"main_chat_{user_id}"
        chat_history = memory_manager.get_session_history(session_hash, limit=5)
        
        postpone_count = task.get("postpone_count", 0)
        
        # Generate Proactive Message
        if postpone_count > 2:
            system_prompt = f"You are a proactive mentor. The user has scheduled the task '{title}' (Context: '{context}') but has postponed it multiple times ({postpone_count} times). Write a short, empathetic message (1-3 sentences) asking if there's a blocker in their way, or if this goal is too big and should be broken down into smaller steps. Do not just blindly remind them; ask about the friction."
        else:
            system_prompt = f"You are a proactive mentor. It is time to check in with the user about their scheduled task: '{title}'. Context: '{context}'. Write a short, encouraging message (1-3 sentences) asking for an update or reminding them."
        
        try:
            existing = memory_manager.get_message_by_id(task['reminder_message_id']) if task.get('reminder_message_id') else None
            ai_message = existing['content'] if existing else await llm_router.get_response("Time to check in on the scheduled task.", system_prompt, chat_history=chat_history)
            
            # Save message to DB with actionable UI
            task_proposal_data = {
                "title": title,
                "task_id": task_id,
                "description": context,
                "auto_execute": True,
                "actions": ["Yes, completed", "Not yet", "Postpone", "Skip for today"]
            }
            ai_message = task_service.save_reminder_message(task, session_hash, ai_message, task_proposal_data)
            if ai_message is None:
                continue
            
            sent = await send_push(user_id, "Mentor Check-in", ai_message, tag=f"task_{task_id}_{task['schedule_time']}", task_service=task_service, memory_manager=memory_manager)
            
            # Mark Task as notified (Fix D4 — never assume completed)
            if sent:
                task_service.mark_notified(task_id)
            
        except Exception as e:
            logger.error(f"Error processing task {task_id}: {e}")

async def run_task_scheduler(memory_manager: MemoryManager = None):
    logger.info("Task Scheduler started.")
    if memory_manager is None:
        memory_manager = MemoryManager()
    task_service = TaskService(memory_manager.db_path)
    
    while True:
        try:
            await process_due_tasks(task_service, memory_manager)
            await process_due_commitments(task_service, memory_manager)
        except asyncio.CancelledError:
            logger.info("Task Scheduler cancelled.")
            break
        except Exception as e:
            logger.error(f"Error in task scheduler loop: {e}")
            
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)

def start_task_scheduler(memory_manager: MemoryManager = None) -> asyncio.Task:
    loop = asyncio.get_running_loop()
    return loop.create_task(run_task_scheduler(memory_manager))


async def process_due_commitments(task_service, memory_manager):
    """Explicit recurring reminders are independent of proactive Pause and quota."""
    from app.accountability import tracker, store
    from app.utils.tz import now_ist_naive
    from app.services.auth_service import OWNER_ID
    now = now_ist_naive()
    day = tracker.accountability_day(now)
    tracker.materialize_day(OWNER_ID, day, db_path=memory_manager.db_path)
    if is_quiet_hours(now, user_id=OWNER_ID, memory_manager=memory_manager):
        return
    since = (now.date() - timedelta(days=1)).isoformat()
    with closing(sqlite3.connect(memory_manager.db_path)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("""SELECT ci.*,c.title FROM commitment_instances ci JOIN commitments c ON c.id=ci.commitment_id
            WHERE ci.user_id=? AND c.is_active=1 AND ci.notified_at IS NULL AND ci.due_time!='' AND ci.due_date>=?
            AND (ci.status='pending' OR (ci.status IN ('unknown','missed') AND ci.recorded_by='system'))
            ORDER BY ci.due_date,ci.due_time LIMIT 20""", (OWNER_ID, since)).fetchall()
    for row in rows:
        item = dict(row)
        if tracker.instance_due_datetime(item) > now:
            continue
        sent = await send_push(OWNER_ID, 'Scheduled reminder', f"Time for {item['title']}. Update your tracker when you’re done.",
                               tag=f"commitment_instance_{item['id']}", task_service=task_service, memory_manager=memory_manager)
        if sent:
            store.mark_instance_notified(item['id'], db_path=memory_manager.db_path)

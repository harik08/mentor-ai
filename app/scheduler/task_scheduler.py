import asyncio
import json
from pywebpush import webpush, WebPushException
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
        
        logger.info(f"Processing due task {task_id} for user {user_id}: {title}")
        
        # Find active session or default session for user
        sessions = memory_manager.get_user_sessions(user_id)
        if not sessions:
            memory_manager.get_current_session(user_id)
            sessions = memory_manager.get_user_sessions(user_id)
            
        session_hash = sessions[0]["session_hash"] if sessions else "default"
        chat_history = memory_manager.get_session_history(session_hash, limit=5)
        
        postpone_count = task.get("postpone_count", 0)
        
        # Generate Proactive Message
        if postpone_count > 2:
            system_prompt = f"You are a proactive mentor. The user has scheduled the task '{title}' (Context: '{context}') but has postponed it multiple times ({postpone_count} times). Write a short, empathetic message (1-3 sentences) asking if there's a blocker in their way, or if this goal is too big and should be broken down into smaller steps. Do not just blindly remind them; ask about the friction."
        else:
            system_prompt = f"You are a proactive mentor. It is time to check in with the user about their scheduled task: '{title}'. Context: '{context}'. Write a short, encouraging message (1-3 sentences) asking for an update or reminding them."
        
        try:
            ai_message = await llm_router.get_response("Time to check in on the scheduled task.", system_prompt, chat_history=chat_history)
            
            # Save message to DB with actionable UI
            task_proposal_data = {
                "title": title,
                "task_id": task_id,
                "description": context,
                "auto_execute": True,
                "actions": ["Yes, completed", "Not yet", "Postpone", "Skip for today"]
            }
            memory_manager.add_chat_message(
                session_hash, 
                "assistant", 
                ai_message,
                task_proposal=json.dumps(task_proposal_data),
                task_status="pending_checkin"
            )
            
            # Get Push Subscriptions
            subs = task_service.get_push_subscriptions(user_id)
            for sub in subs:
                try:
                    webpush(
                        subscription_info=sub,
                        data=json.dumps({"title": "Mentor Check-in", "body": ai_message}),
                        vapid_private_key=settings.VAPID_PRIVATE_KEY,
                        vapid_claims={"sub": settings.VAPID_SUBJECT}
                    )
                except WebPushException as ex:
                    logger.error(f"WebPush failed: {repr(ex)}")
            
            # Mark Task as completed
            task_service.update_task_status(task_id, 1)
            
        except Exception as e:
            logger.error(f"Error processing task {task_id}: {e}")

async def run_task_scheduler(memory_manager: MemoryManager = None):
    logger.info("Task Scheduler started.")
    task_service = TaskService()
    if memory_manager is None:
        memory_manager = MemoryManager()
    
    while True:
        try:
            await process_due_tasks(task_service, memory_manager)
        except asyncio.CancelledError:
            logger.info("Task Scheduler cancelled.")
            break
        except Exception as e:
            logger.error(f"Error in task scheduler loop: {e}")
            
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)

def start_task_scheduler(memory_manager: MemoryManager = None) -> asyncio.Task:
    loop = asyncio.get_running_loop()
    return loop.create_task(run_task_scheduler(memory_manager))

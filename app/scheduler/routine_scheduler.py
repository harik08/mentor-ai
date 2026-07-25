import asyncio
import json
from datetime import datetime
import uuid
from pywebpush import webpush, WebPushException
from app.memory.memory_manager import MemoryManager
from app.services.task_service import TaskService
from app.services.router import llm_router
from app.config.settings import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

CHECK_INTERVAL_SECONDS = 30  # Check frequently enough to avoid missing minute boundaries

# Dict in memory to prevent double trigger within the same minute: {routine_id: "YYYY-MM-DD"}
triggered_today = {}

async def process_routine_schedules(memory_manager: MemoryManager, task_service: TaskService):
    user_id = 12345 # Default matching other layers
    
    # 1. Fetch user routines
    routines = memory_manager.get_user_routines(user_id)
    if not routines:
        return
        
    now = datetime.now()
    current_time_str = now.strftime("%H:%M")
    current_date_str = now.strftime("%Y-%m-%d")
    
    for routine in routines:
        if routine.get("is_enabled", 1) == 0:
            continue
            
        if routine.get("trigger_type") != "schedule":
            continue
            
        schedule_time = routine.get("schedule_time") # Expected format "HH:MM"
        if not schedule_time:
            continue
            
        routine_id = routine["id"]
        
        # Trigger matches scheduled time and hasn't run today yet
        if schedule_time == current_time_str:
            if triggered_today.get(routine_id) == current_date_str:
                continue
                
            logger.info(f"Triggering scheduled routine {routine_id} ({routine['name']}) at {schedule_time}")
            triggered_today[routine_id] = current_date_str
            
            # Start or reuse the chat session
            session = memory_manager.get_routine_session(user_id, routine_id)
            session_hash = ""
            notification_body = ""
            
            if session:
                session_hash = session["session_hash"]
                # Reuse the existing session, set as active
                memory_manager.set_current_session(user_id, session_hash, session["title"])
                notification_body = f"Time for your scheduled {routine['name']}! Let's continue."
            else:
                # Start a brand new session
                session_hash = str(uuid.uuid4())
                title = f"{routine['name']} Session"
                memory_manager.set_current_session(user_id, session_hash, title)
                memory_manager.set_session_routine_id(session_hash, routine_id)
                
                # Pre-generate AI welcome greeting using routine prompt rules
                system_prompt = f"You are assisting the user with their routine: '{routine['name']}'. Instructions: '{routine['system_instruction']}'. Write a warm, encouraging welcome message (1-2 sentences) starting this routine chat session."
                try:
                    ai_welcome = await llm_router.get_response("Start the custom routine.", system_prompt, chat_history=[])
                    memory_manager.add_chat_message(session_hash, "ai", ai_welcome)
                except Exception as welcome_err:
                    logger.error(f"Failed to generate scheduled welcome message: {welcome_err}")
                    ai_welcome = f"Let's start your {routine['name']} routine. How can I help you today?"
                    memory_manager.add_chat_message(session_hash, "ai", ai_welcome)
                notification_body = ai_welcome
                
            # Send Push Notification
            subs = task_service.get_push_subscriptions(user_id)
            if subs:
                from app.config.settings import get_vapid_credentials
                creds = get_vapid_credentials()
                logger.info(f"Sending push notifications to {len(subs)} client(s) for routine {routine['name']}")
                for sub in subs:
                    try:
                        webpush(
                            subscription_info=sub,
                            data=json.dumps({
                                "title": routine["name"],
                                "body": notification_body[:100] + "..." if len(notification_body) > 100 else notification_body
                            }),
                            vapid_private_key=creds["private_key"],
                            vapid_claims={"sub": creds["subject"]}
                        )
                    except WebPushException as ex:
                        logger.error(f"WebPush failed for routine trigger: {repr(ex)}")
            else:
                logger.info(f"No push subscriptions found to notify for routine {routine['name']}")

async def run_routine_scheduler():
    logger.info("Routine Scheduler loop started.")
    memory_manager = MemoryManager()
    task_service = TaskService()
    
    while True:
        try:
            await process_routine_schedules(memory_manager, task_service)
        except asyncio.CancelledError:
            logger.info("Routine Scheduler cancelled.")
            break
        except Exception as e:
            logger.error(f"Error in routine scheduler loop: {e}")
            
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)

def start_routine_scheduler() -> asyncio.Task:
    loop = asyncio.get_running_loop()
    return loop.create_task(run_routine_scheduler())

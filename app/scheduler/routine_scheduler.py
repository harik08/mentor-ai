import asyncio
import sqlite3
from contextlib import closing
from datetime import datetime
from app.services.notification_service import send_push, is_quiet_hours
from app.memory.memory_manager import MemoryManager
from app.services.task_service import TaskService
from app.utils.tz import now_ist_naive
from app.utils.logger import get_logger

logger = get_logger(__name__)

CHECK_INTERVAL_SECONDS = 30  # Check frequently enough to avoid missing minute boundaries

async def process_routine_schedules(memory_manager: MemoryManager, task_service: TaskService):
    user_id = 12345 # Default matching other layers
    
    # 1. Fetch user routines
    routines = memory_manager.get_user_routines(user_id)
    if not routines:
        return
        
    now = now_ist_naive()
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
        
        if schedule_time > current_time_str or is_quiet_hours(now,user_id,memory_manager):
            continue
        tag = f"routine_{routine_id}_{current_date_str}"
        with closing(sqlite3.connect(memory_manager.db_path)) as conn:
            sent = conn.execute("SELECT 1 FROM push_deliveries WHERE user_id=? AND tag=? AND status='sent'", (user_id,tag)).fetchone()
        if sent:
            continue
        # Opening the app starts the conversation; a schedule need not spend tokens or switch chats.
        session = memory_manager.get_routine_session(user_id,routine_id)
        await send_push(user_id,routine['name'],f"Time for your scheduled {routine['name']}. Open your mentor when you're ready.",
                        tag=tag,task_service=task_service,memory_manager=memory_manager,
                        url='/?session=' + session['session_hash'] if session else '/')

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

import asyncio
import json
from datetime import datetime
from app.memory.memory_manager import MemoryManager
from app.services.task_service import TaskService
from app.services.router import llm_router
from app.config.settings import settings
from app.utils.tz import today_ist
from app.utils.logger import get_logger

logger = get_logger(__name__)

CHECK_INTERVAL_SECONDS = 300  # Check every 5 minutes

async def generate_daily_briefing(user_id: int, memory_manager: MemoryManager) -> dict:
    """Generates (or updates) today's daily briefing for the user using LLM and memory context."""
    today = today_ist().isoformat()
    
    audit = memory_manager.get_life_audit(user_id) or {}
    status_data = memory_manager.get_mentor_status(user_id) or {}
    directives = [d.get("directive") for d in status_data.get("directives", []) if d.get("status") == "assigned"]
    
    session_hash = f"main_chat_{user_id}"
    chat_history = memory_manager.get_session_history(session_hash, limit=5)
    
    prompt = (
        f"You are an interactive, genuine AI Mentor. It is today ({today}).\n"
        f"User Life Goals / Audit context: {json.dumps(audit)}\n"
        f"Active Directives: {json.dumps(directives)}\n\n"
        "Instead of a motivational summary, ask a direct, genuine, conversational question about their day. "
        "For example: 'Hey, what did you end up doing today?' or 'You were supposed to complete [Task], did you get it done?'\n"
        "Respond in valid JSON with exactly the following field:\n"
        "{\n"
        '  "message": "Your short interactive question (zero emojis)."\n'
        "}\n"
        "Do not include markdown backticks around the JSON."
    )
    
    try:
        raw_response = await llm_router.get_response("Generate daily briefing check-in.", prompt, chat_history=chat_history)
        cleaned = raw_response.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        data = json.loads(cleaned)
        
        progress_summary = ""
        direction_note = ""
        suggested_actions = []
        message = data.get("message", raw_response)
        
        memory_manager.save_daily_briefing(
            user_id=user_id,
            briefing_date=today,
            progress_summary=progress_summary,
            direction_note=direction_note,
            suggested_actions_json="[]",
            message=message
        )
        
        return {
            "user_id": user_id,
            "briefing_date": today,
            "progress_summary": progress_summary,
            "direction_note": direction_note,
            "suggested_actions": suggested_actions,
            "message": message
        }
    except Exception as e:
        logger.error(f"Error generating daily briefing for user {user_id}: {e}")
        return {
            "user_id": user_id,
            "briefing_date": today,
            "progress_summary": "",
            "direction_note": "",
            "suggested_actions": [],
            "message": "Welcome back! What are you working on today?"
        }

from app.memory.memory_manager import MemoryManager
from app.services.task_service import TaskService
from app.utils.logger import get_logger

logger = get_logger(__name__)
task_service = TaskService()

def format_memories_for_prompt(user_id: int, memory_manager: MemoryManager) -> str:
    """
    Retrieves the user's memories and active tasks, formatting them into a cohesive
    'Mental Map of the User' to be injected into the system prompt.
    """
    memories = memory_manager.get_user_memories(user_id)
    tasks = []
    try:
        all_tasks = task_service.get_tasks(user_id)
        # Filter for pending tasks
        tasks = [t for t in all_tasks if t.get("is_completed", 0) == 0]
    except Exception as e:
        logger.error(f"Failed to fetch tasks for memory context: {e}")
    
    has_memories = any(len(items) > 0 for items in memories.values()) or len(tasks) > 0
    
    if not has_memories:
        return (
            "[MENTAL MAP OF THE USER]\n"
            "This is a new user with no saved history yet. Let the conversation develop naturally, "
            "listen actively, and get to know them as you chat."
        )
        
    formatted = "[MENTAL MAP OF THE USER (ONGOING STORY, PROJECTS & PRIORITIES)]\n\n"
    
    if memories.get("stable"):
        formatted += "Core context (background, values, long-term preferences):\n"
        for m in memories["stable"]:
            formatted += f"- {m['content']}\n"
        formatted += "\n"
        
    if memories.get("dynamic"):
        formatted += "Ongoing situation & projects (current focus, active goals, mood):\n"
        for m in memories["dynamic"]:
            formatted += f"- {m['content']}\n"
        formatted += "\n"

    if tasks:
        formatted += "Active commitments & pending tasks:\n"
        for t in tasks:
            schedule = f" (Scheduled: {t['schedule_time']})" if t.get("schedule_time") else ""
            desc = f" - {t['description']}" if t.get("description") else ""
            formatted += f"- \"{t['title']}\"{schedule}{desc}\n"
        formatted += "\n"
        
    if memories.get("pattern"):
        formatted += "Observed communication patterns & tendencies:\n"
        for m in memories["pattern"]:
            formatted += f"- {m['content']}\n"
        formatted += "\n"

    # Include recent conversation summaries for broader context
    summaries = memory_manager.get_conversation_summaries(user_id, limit=5)
    if summaries:
        formatted += "Recent conversation summaries:\n"
        for s in summaries:
            formatted += f"- {s['summary']}\n"
        formatted += "\n"
    
    # Include Real-Time Temporal & Calendar Context
    try:
        from app.utils.temporal_context import get_temporal_summary
        # Retrieve timestamp of last interaction if available
        recent_history = memory_manager.get_session_history("current", limit=2)
        last_msg_time = recent_history[-1].get("created_at") if recent_history else None
        
        temporal_summary = get_temporal_summary(user_id, last_message_time=last_msg_time)
        formatted += f"\n{temporal_summary}\n\n"
    except Exception as temp_err:
        logger.error(f"Failed to append temporal summary: {temp_err}")

    formatted += (
        "CRITICAL INSTRUCTIONS FOR USING THIS MENTAL MAP & TEMPORAL CONTEXT:\n"
        "- This map represents your ongoing personal knowledge of who the user is and their real-world time context.\n"
        "- Bring up these details, projects, and goals ORGANICALLY-the exact same way a close friend or mentor would when catching up.\n"
        "- NEVER cite these items as database records, task list items, or system notes (e.g. NEVER say 'According to your task list' or 'You have task #2').\n"
        "- When the user is chatting casually, use your curiosity about these ongoing projects/commitments to guide the conversation naturally."
    )
    
    return formatted



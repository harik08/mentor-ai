"""
app/memory/memory_retriever.py — Mental Map and Memory Formatting for System Prompt.
Separates static identity memories from volatile context and integrates accountability store.
"""
import json
from typing import Optional

from app.config.settings import settings
from app.memory.memory_manager import MemoryManager
from app.accountability import store
from app.services.task_service import TaskService
from app.utils.chat_time import when
from app.utils.logger import get_logger

logger = get_logger(__name__)
task_service = TaskService()

def memory_line(item):
    source = {'owner': 'owner supplied', 'derived': 'AI interpretation of user messages', 'legacy': 'older memory; source unverified'}.get(item.get('source_kind'), 'source unverified')
    recorded = when(item.get('updated_at') or item.get('created_at')) or 'date unknown'
    return f"- {item['content']} [{source}; recorded {recorded}]"


def format_identity_memories(user_id: int, memory_manager: MemoryManager) -> str:
    """
    Formats the static identity memories (stable background + observed communication patterns).
    Placed in the cache-stable prefix above === VOLATILE ===.
    """
    memories = memory_manager.get_user_memories(user_id)
    sections = []
    
    if memories.get("stable"):
        lines = ["Core context (background, values, long-term preferences):"]
        for m in memories["stable"]:
            lines.append(memory_line(m))
        sections.append("\n".join(lines))
        
    if memories.get("pattern"):
        lines = ["Observed communication patterns & tendencies:"]
        for m in memories["pattern"]:
            lines.append(memory_line(m))
        sections.append("\n".join(lines))
        
    return "\n\n".join(sections)


def format_memories_for_prompt(
    user_id: int,
    memory_manager: MemoryManager,
    include_legacy_prose: bool = False,
    include_identity: bool = True
) -> str:
    """
    Retrieves and formats memories into the Mental Map of the User.
    If include_legacy_prose is False (default when ACC_ENABLED=True), tasks and goals
    prose is omitted to avoid token waste, as they are provided by the [ACCOUNTABILITY STATE] packet.
    """
    memories = memory_manager.get_user_memories(user_id)
    
    formatted_parts = []
    
    if include_identity and memories.get("stable"):
        lines = ["Core context (background, values, long-term preferences):"]
        for m in memories["stable"]:
            lines.append(memory_line(m))
        formatted_parts.append("\n".join(lines))
        
    if memories.get("dynamic"):
        lines = ["Ongoing situation & projects (current focus, active goals, mood):"]
        for m in memories["dynamic"]:
            lines.append(memory_line(m))
        formatted_parts.append("\n".join(lines))
        
    if include_identity and memories.get("pattern"):
        lines = ["Observed communication patterns & tendencies:"]
        for m in memories["pattern"]:
            lines.append(memory_line(m))
        formatted_parts.append("\n".join(lines))
        
    if include_legacy_prose:
        tasks = []
        try:
            all_tasks = task_service.get_tasks(user_id)
            tasks = [t for t in all_tasks if t.get("is_completed", 0) == 0]
        except Exception as e:
            logger.error(f"Failed to fetch tasks for memory context: {e}")
            
        all_goals = []
        try:
            all_goals = memory_manager.get_user_goals(user_id)
        except Exception as e:
            logger.error(f"Failed to fetch goals for memory context: {e}")
            
        active_goals = [g for g in all_goals if g.get("status") == "active"]
        completed_goal_count = sum(1 for g in all_goals if g.get("status") == "completed")
        
        if tasks:
            t_lines = ["Active commitments & pending tasks:"]
            for t in tasks:
                schedule = f" (Scheduled: {t['schedule_time']})" if t.get("schedule_time") else ""
                desc = f" - {t['description']}" if t.get("description") else ""
                t_lines.append(f"- \"{t['title']}\"{schedule}{desc}")
            formatted_parts.append("\n".join(t_lines))
            
        if active_goals:
            g_lines = ["Active focus goals & action plans:"]
            for g in active_goals:
                progress = g.get("progress_pct") if g.get("progress_pct") is not None else int(round(float(g.get("progress") or 0)))
                category = g.get("category") or "General"
                due = f", due {g['due_date']}" if g.get("due_date") else ""
                g_lines.append(f"- \"{g['title']}\" [{category}, {progress}% complete{due}]")
            if completed_goal_count:
                g_lines.append(f"(The user has completed {completed_goal_count} past goal(s))")
            formatted_parts.append("\n".join(g_lines))
            
    if not formatted_parts:
        if not include_identity:
            return ""
        return (
            "[MENTAL MAP OF THE USER]\n"
            "This is a new user with no saved history yet. Let the conversation develop naturally."
        )
        
    return "[MENTAL MAP OF THE USER (ONGOING STORY, PROJECTS & PRIORITIES)]\n\n" + "\n\n".join(formatted_parts)

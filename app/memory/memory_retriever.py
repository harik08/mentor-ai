from app.memory.memory_manager import MemoryManager
from app.utils.logger import get_logger

logger = get_logger(__name__)

def format_memories_for_prompt(user_id: int, memory_manager: MemoryManager) -> str:
    """
    Retrieves the user's memories and formats them into a readable string
    to be injected into the system prompt.
    """
    memories = memory_manager.get_user_memories(user_id)
    
    # Check if there are any memories at all
    has_memories = any(len(items) > 0 for items in memories.values())
    
    if not has_memories:
        return (
            "WHAT YOU KNOW ABOUT THIS USER:\n"
            "Nothing yet. This is a new user. Let the conversation develop naturally "
            "and pick up on things as they come up."
        )
        
    formatted = "WHAT YOU KNOW ABOUT THIS USER:\n\n"
    
    if memories.get("stable"):
        formatted += "Core context (long-term facts, preferences, background):\n"
        for m in memories["stable"]:
            formatted += f"- {m['content']}\n"
        formatted += "\n"
        
    if memories.get("dynamic"):
        formatted += "Current situation (active goals, projects, mood):\n"
        for m in memories["dynamic"]:
            formatted += f"- {m['content']}\n"
        formatted += "\n"
        
    if memories.get("pattern"):
        formatted += "Communication patterns (observed tendencies):\n"
        for m in memories["pattern"]:
            formatted += f"- {m['content']}\n"

    # Include recent conversation summaries for broader context
    summaries = memory_manager.get_conversation_summaries(user_id, limit=5)
    if summaries:
        formatted += "\nRECENT CONVERSATION SUMMARIES:\n"
        for s in summaries:
            formatted += f"- {s['summary']}\n"
    
    # Include response preference examples from feedback
    try:
        liked_responses = memory_manager.get_recent_feedback(user_id, rating="thumbs_up", limit=5)
        if liked_responses:
            formatted += "\nRESPONSE STYLE PREFERENCES (examples of responses the user liked):\n"
            for fb in liked_responses:
                # Truncate long responses to keep prompt manageable
                ai_snippet = fb["ai_response"][:200] + "..." if len(fb["ai_response"]) > 200 else fb["ai_response"]
                formatted += f"- When asked \"{fb['user_message'][:80]}\", they liked: \"{ai_snippet}\"\n"
            formatted += "Aim to match this style and tone in your responses.\n"
    except Exception:
        pass  # Don't break the prompt if feedback retrieval fails
    
    formatted += "\nUse this context naturally. Don't reference it explicitly or quiz the user about it. Let it inform your responses without being obvious about it."
    
    return formatted

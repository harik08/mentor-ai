import asyncio
from app.memory.memory_manager import MemoryManager
from app.memory.memory_extractor import extract_and_update_memories, generate_conversation_summary, generate_summary_and_title
from app.utils.logger import get_logger

logger = get_logger(__name__)

# Cooldown period in minutes — sessions inactive for this long get summarized
COOLDOWN_MINUTES = 30

# How often the scheduler checks for stale sessions (in seconds)
CHECK_INTERVAL_SECONDS = 120

# Keep this many recent messages after summarization
KEEP_RECENT_MESSAGES = 10


async def process_stale_session(session: dict, memory_manager: MemoryManager, is_cooldown: bool = False):
    """
    Processes a single stale session:
    1. Retrieves unsummarized messages
    2. Generates an intelligent title and concise summary
    3. Updates the session title in the database
    4. Extracts and updates long-term memories
    5. Saves the summary to the database
    6. Cleans up old messages
    """
    session_hash = session["session_hash"]
    user_id = session["user_id"]
    
    try:
        # Get messages that haven't been summarized yet
        unsummarized = memory_manager.get_unsummarized_messages(session_hash)
        
        from app.config.settings import settings
        min_msgs = getattr(settings, "MIN_COOLDOWN_MESSAGES", 5) if is_cooldown else 2
        
        if not unsummarized or len(unsummarized) < min_msgs:
            logger.info(f"Session {session_hash} has {len(unsummarized) if unsummarized else 0} unsummarized messages (required: {min_msgs}), skipping summarization.")
            return
        
        logger.info(f"Processing stale session {session_hash} for user {user_id} ({len(unsummarized)} messages)")
        
        # Get existing summary for this session if it exists
        existing_summaries = memory_manager.get_session_summaries(session_hash)
        existing_summary = existing_summaries[0]["summary"] if existing_summaries else None
        
        # Generate a concise summary (merging existing one if present) and intelligent title in 1 call
        result = await generate_summary_and_title(unsummarized, existing_summary=existing_summary)
        summary = result.get("summary")
        title = result.get("title")
        
        if not summary:
            logger.warning(f"Failed to generate summary/title for session {session_hash}")
            return
            
        # Update the session title only if the user hasn't manually named it and it hasn't been auto-named yet
        is_manually_named = session.get("manually_named", 0) == 1
        is_auto_named = session.get("auto_named", 0) == 1
        if title and not is_manually_named and not is_auto_named:
            logger.info(f"Updating session {session_hash} title to: {title}")
            memory_manager.update_session_title(session_hash, title)
        else:
            reason = "manually named" if is_manually_named else "already auto-named" if is_auto_named else "no title generated"
            logger.info(f"Session {session_hash} title change bypassed. Reason: {reason}.")

        
        # Extract and update long-term memories from the conversation
        await extract_and_update_memories(user_id, unsummarized, memory_manager)
        
        # Analyze progress, capabilities, mindset, and goals from the session
        try:
            from app.services.reflection_agent import analyze_mentee_progress
            await analyze_mentee_progress(user_id, session_hash, unsummarized, memory_manager)
        except Exception as ref_err:
            logger.error(f"Failed to run background cognitive reflection: {ref_err}")
        
        # Save the summary
        period_start = unsummarized[0].get("created_at", "")
        period_end = unsummarized[-1].get("created_at", "")
        
        memory_manager.save_conversation_summary(
            user_id=user_id,
            session_hash=session_hash,
            summary=summary,
            message_count=len(unsummarized),
            period_start=period_start,
            period_end=period_end
        )
        
        # Clean up old messages, keeping only the most recent
        memory_manager.delete_old_messages(session_hash, keep_recent=KEEP_RECENT_MESSAGES)
        
        logger.info(f"Successfully summarized session {session_hash}: {summary[:100]}...")

        
    except Exception as e:
        logger.error(f"Error processing stale session {session_hash}: {e}")


async def check_and_summarize_active_session(user_id: int, session_hash: str, memory_manager: MemoryManager):
    """
    Checks if the active session meets/exceeds the message count threshold.
    If so, runs the memory extraction, summarization, and database pruning asynchronously.
    """
    try:
        from app.config.settings import settings
        threshold = getattr(settings, "ACTIVE_SESSION_SUMMARIZATION_THRESHOLD", 20)
        
        count = memory_manager.get_chat_message_count(session_hash)
        if count >= threshold:
            logger.info(f"Active session {session_hash} has reached {count} messages (threshold: {threshold}). Summarizing...")
            
            session = memory_manager.get_session_by_hash(session_hash)
            if not session:
                session = {
                    "session_hash": session_hash,
                    "user_id": user_id,
                    "manually_named": 0,
                    "auto_named": 0
                }
            await process_stale_session(session, memory_manager, is_cooldown=False)
    except Exception as e:
        logger.error(f"Error checking active session {session_hash} for summarization: {e}")


async def summarization_loop(memory_manager: MemoryManager):
    """
    Background loop that periodically checks for stale sessions
    and processes them through the summarization pipeline.
    """
    logger.info(f"Summarization scheduler started (cooldown: {COOLDOWN_MINUTES}min, interval: {CHECK_INTERVAL_SECONDS}s)")
    
    while True:
        try:
            stale_sessions = memory_manager.get_stale_sessions(cooldown_minutes=COOLDOWN_MINUTES)
            
            if stale_sessions:
                logger.info(f"Found {len(stale_sessions)} stale session(s) to summarize")
                
                for session in stale_sessions:
                    await process_stale_session(session, memory_manager, is_cooldown=True)
            
        except Exception as e:
            logger.error(f"Error in summarization loop: {e}")
        
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)


def start_summarization_scheduler(memory_manager: MemoryManager):
    """
    Starts the background summarization scheduler as an asyncio task.
    Should be called during application startup.
    """
    task = asyncio.create_task(summarization_loop(memory_manager))
    logger.info("Background summarization scheduler task created.")
    return task

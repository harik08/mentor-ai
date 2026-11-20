import asyncio
import json
import time
import sqlite3
from app.memory.memory_manager import MemoryManager
from app.memory.memory_extractor import extract_and_update_memories, generate_summary_and_title
from app.utils.logger import get_logger

logger = get_logger(__name__)

# Cooldown period in minutes — sessions inactive for this long get summarized
COOLDOWN_MINUTES = 30

# How often the scheduler checks for stale sessions (in seconds)
CHECK_INTERVAL_SECONDS = 120

# Keep this many recent messages after summarization
KEEP_RECENT_MESSAGES = 10


# ponytail: one API worker owns jobs; use durable claims before running multiple workers.
_processing_sessions = set()


async def process_stale_session(session: dict, memory_manager: MemoryManager, is_cooldown: bool = False):
    key = (memory_manager.db_path, session["session_hash"])
    if key in _processing_sessions:
        return
    _processing_sessions.add(key)
    try:
        await _summarize_session(session, memory_manager, is_cooldown)
    except Exception as e:
        logger.error(f"Error processing stale session {session['session_hash']}: {e}")
    finally:
        _processing_sessions.discard(key)


async def _summarize_session(session, memory_manager, is_cooldown):
    from app.config.settings import settings
    session_hash, user_id = session["session_hash"], session["user_id"]
    unsummarized = memory_manager.get_unsummarized_messages(session_hash)
    min_msgs = settings.MIN_COOLDOWN_MESSAGES if is_cooldown else 2
    if len(unsummarized) < min_msgs:
        return
    previous = memory_manager.get_session_summaries(session_hash)
    existing_summary = previous[-1]["summary"] if previous else None
    result = await generate_summary_and_title(unsummarized, existing_summary=existing_summary)
    summary = result.get("summary")
    if not summary:
        return
    saved = memory_manager.save_conversation_summary(
        user_id=user_id, session_hash=session_hash, summary=summary,
        message_count=len(unsummarized), period_start=unsummarized[0]["created_at"],
        period_end=unsummarized[-1]["created_at"], source_messages=unsummarized,
        expected_summary=existing_summary, title=result.get("title"), keep_recent=KEEP_RECENT_MESSAGES
    )
    if not saved:
        logger.info("Summary source changed; leaving it for the next check")
        return
    await process_derived_jobs(memory_manager, session_hash=session_hash)
    logger.info('Summarized %s messages for session %s', len(unsummarized),session_hash)


async def process_derived_jobs(memory_manager, session_hash=None):
    with memory_manager._get_connection() as conn:
        conn.row_factory = sqlite3.Row
        jobs = [dict(row) for row in conn.execute('SELECT * FROM derived_memory_jobs WHERE next_attempt_at<=? ORDER BY id LIMIT 10', (time.time(),))]
    for job in jobs:
        if session_hash and job['session_hash'] != session_hash:
            continue
        key = (memory_manager.db_path,job['session_hash'])
        if not session_hash and key in _processing_sessions:
            continue
        if not session_hash:
            _processing_sessions.add(key)
        try:
            await _process_derived_job(memory_manager,job)
        finally:
            if not session_hash:
                _processing_sessions.discard(key)


async def _process_derived_job(memory_manager,job):
    messages = json.loads(job['source_messages'])
    with memory_manager._get_connection() as conn:
        valid = memory_manager._messages_match(conn,job['session_hash'],messages)
        if not valid:
            conn.execute('DELETE FROM derived_memory_jobs WHERE id=?', (job['id'],))
            return
    memory_done, reflection_done = bool(job['memory_done']),bool(job['reflection_done'])
    if not memory_done:
        memory_done = bool(await extract_and_update_memories(job['user_id'],messages,memory_manager,session_hash=job['session_hash']))
        with memory_manager._get_connection() as conn:
            conn.execute('UPDATE derived_memory_jobs SET memory_done=? WHERE id=?', (int(memory_done),job['id']))
    if not reflection_done:
        from app.services.reflection_agent import analyze_mentee_progress
        reflection_done = bool(await analyze_mentee_progress(job['user_id'],job['session_hash'],messages,memory_manager))
    with memory_manager._get_connection() as conn:
        if memory_done and reflection_done:
            conn.execute('DELETE FROM derived_memory_jobs WHERE id=?', (job['id'],))
        else:
            conn.execute('UPDATE derived_memory_jobs SET reflection_done=?,attempts=attempts+1,next_attempt_at=? WHERE id=?',
                         (int(reflection_done),time.time()+min(3600,60*2**min(job['attempts'],6)),job['id']))

async def check_and_summarize_active_session(user_id: int, session_hash: str, memory_manager: MemoryManager):
    """
    Checks if the active session meets/exceeds the message count threshold.
    If so, runs the memory extraction, summarization, and database pruning asynchronously.
    """
    try:
        from app.config.settings import settings
        threshold = getattr(settings, "ACTIVE_SESSION_SUMMARIZATION_THRESHOLD", 20)
        
        count = len(memory_manager.get_unsummarized_messages(session_hash))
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
            await process_derived_jobs(memory_manager)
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

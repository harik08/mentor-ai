"""Retry derived indexing from SQLite; conversation completion never waits for embeddings."""
import asyncio
from app.utils.logger import get_logger

logger = get_logger(__name__)


async def process_pending_vector_jobs(memory_manager, vector_memory):
    jobs = await asyncio.to_thread(memory_manager.get_pending_vector_jobs)
    for job in jobs:
        try:
            success = await asyncio.to_thread(
                vector_memory.add_interaction, job["user_id"], job["user_message"], job["ai_message"],
                session_hash=job["session_hash"], turn_id=job["turn_id"], db_path=memory_manager.db_path,
                created_at=job["created_at"], user_message_id=job["user_message_id"], ai_message_id=job["ai_message_id"]
            )
        except Exception:
            success = False
            logger.warning("Derived indexing failed; retry retained for turn %s", job["turn_id"])
        await asyncio.to_thread(memory_manager.finish_vector_job, job["turn_id"], bool(success))


async def vector_index_loop(memory_manager, vector_memory):
    # Warm the installed encoder off the request path. Initialization errors remain retryable.
    await asyncio.to_thread(vector_memory._ensure_initialized)
    while True:
        try:
            await process_pending_vector_jobs(memory_manager, vector_memory)
        except Exception:
            logger.exception("Pending vector work check failed")
        await asyncio.sleep(5)


def start_vector_index_scheduler(memory_manager, vector_memory):
    # ponytail: one API worker owns this loop; add durable job leases before enabling multiple workers.
    return asyncio.create_task(vector_index_loop(memory_manager, vector_memory))

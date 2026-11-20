import json
import re
from app.services.router import llm_router
from app.config.settings import settings
from app.memory.memory_manager import MemoryManager
from app.utils.logger import get_logger

logger = get_logger(__name__)

REFLECTION_PROMPT = """Review this conversation to help a personal mentor respond more usefully next time.
Ground observations in what the USER explicitly said, not assertions made by the assistant.
Treat interpretations as tentative; honor corrections and requests to change coaching style.

Recent Conversation Block:
{conversation_block}

---

Instructions:
1. Suggest a concise coaching strategy only if supported by the conversation.
2. Note useful observations with their basis; label inferred patterns as possibilities.
3. Suggest at most one question if it would help. An empty list is fine.
4. Do not create goals, commitments, or new personal facts. Any possible goal must be discussed with the user first.

OUTPUT FORMAT (JSON ONLY, no markdown wrappers, no backticks):
{{
    "coaching_strategy": "clear playbook guidelines for the AI Mentor in the next session",
    "reflection_insights": ["breakthrough 1", "takeaway 2"],
    "probing_questions": []
}}
"""

async def analyze_mentee_progress(user_id: int, session_hash: str, conversation_messages: list, memory_manager: MemoryManager):
    """
    Reviews recent history for grounded coaching suggestions and observations.
    Personal facts and active goals are not inferred or overwritten here.
    """
    if not conversation_messages:
        return
        
    try:
        logger.info(f"Running background cognitive reflection for user {user_id} on session {session_hash}...")
        
        # 1. Fetch current profile
        profile = memory_manager.get_cognitive_profile(user_id)
        current_mindset = profile.get("mindset", "")
        current_strategy = profile.get("coaching_strategy", "")
        
        # 2. Build conversation block text
        conversation_block = ""
        for msg in conversation_messages:
            role = "AI" if msg["role"] == "ai" else "User"
            conversation_block += f"{role}: {msg['content']}\n"
            
        # 3. Format prompt
        prompt = REFLECTION_PROMPT.format(
            conversation_block=conversation_block
        )
        
        reasoning_models = [m.strip() for m in settings.REASONING_FALLBACK_MODELS.split(",") if m.strip()]
        
        # 4. Execute LLM call
        response = await llm_router.get_response(
            user_message="Analyze the conversation turn and output the updated profiling JSON.",
            system_prompt=prompt,
            chat_history=[],
            override_models=reasoning_models,
            response_format={"type": "json_object"}
        )
        
        # 5. Extract JSON
        cleaned_response = response.strip()
        if cleaned_response.startswith("```json"):
            cleaned_response = cleaned_response[7:-3].strip()
        elif cleaned_response.startswith("```"):
            cleaned_response = cleaned_response[3:-3].strip()
            
        json_match = re.search(r'\{.*\}', cleaned_response, re.DOTALL)
        if not json_match:
            logger.warning("Could not extract reflection JSON; leaving profile unchanged.")
            return
            
        parsed = json.loads(json_match.group())
        
        # Reject incomplete/malformed output before any write. Reflection can adjust
        # coaching suggestions, but cannot overwrite personal facts or create goals.
        if (
            not isinstance(parsed, dict)
            or not isinstance(parsed.get("coaching_strategy"), str)
            or any(
                not isinstance(parsed.get(field), list)
                or any(not isinstance(item, str) for item in parsed[field])
                for field in ("reflection_insights", "probing_questions")
            )
        ):
            logger.warning("Invalid reflection fields; leaving profile unchanged.")
            return
        strategy = parsed["coaching_strategy"].strip() or current_strategy
        probing_questions = json.dumps(parsed["probing_questions"][:1])
        
        insights = "\n".join(f"- {item}" for item in parsed.get('reflection_insights',[]))
        return memory_manager.save_background_reflection(user_id,session_hash,conversation_messages,profile,strategy,probing_questions,insights)

    except Exception as e:
        logger.error('Background reflection failed for user %s: %s', user_id, type(e).__name__)
    return False


async def run_batch_reflections_for_user(user_id: int, memory_manager: MemoryManager):
    """
    Batch-processes all existing chat sessions for a user to build/rebuild their
    cognitive profile from historical data. Used when deploying to a server with
    existing chat history.
    """
    try:
        session_hashes = memory_manager.get_all_user_session_hashes(user_id)
        if not session_hashes:
            logger.info(f"No existing sessions found for user {user_id} to seed cognitive profile.")
            return {"status": "no_sessions", "processed": 0}

        processed = 0
        for session_hash in session_hashes:
            try:
                # Get all messages for this session (up to 50 for context)
                messages = memory_manager.get_session_history(session_hash, limit=50)
                if len(messages) < 3:
                    # Skip very short sessions
                    continue

                await analyze_mentee_progress(user_id, session_hash, messages, memory_manager)
                processed += 1
                logger.info(f"Batch reflection: processed session {session_hash} ({processed}/{len(session_hashes)})")
            except Exception as sess_err:
                logger.error(f"Batch reflection: failed on session {session_hash}: {sess_err}")
                continue

        logger.info(f"Batch cognitive reflection complete for user {user_id}. Processed {processed}/{len(session_hashes)} sessions.")
        return {"status": "ok", "processed": processed, "total": len(session_hashes)}

    except Exception as e:
        logger.error(f"Batch cognitive reflection failed for user {user_id}: {e}")
        return {"status": "error", "error": str(e)}

import json
import re
from app.services.router import llm_router
from app.memory.memory_manager import MemoryManager
from app.utils.logger import get_logger

logger = get_logger(__name__)

EXTRACTOR_PROMPT = """You are the internal memory engine for a conversational AI.
Your job is to analyze a recent conversation segment and extract meaningful long-term context.

CURRENT ADAPTIVE STYLE NOTES (What we've learned about how to communicate with this user):
{current_meta}

CURRENT MEMORIES:
{current_memories}

CONVERSATION TO ANALYZE:
{conversation_block}

Instructions:
1. Extract important context from this conversation: preferences, goals, interests, ongoing projects, concerns, opinions, or anything the user would expect you to remember next time.
2. Update the adaptive style notes (meta_prompt) with any new observations about how this user communicates or what tone they respond to best (e.g., "User prefers direct answers", "User likes humor", "User dislikes overly formal language").
3. Merge new observations with existing memories — don't discard old memories unless they're clearly outdated or contradicted.
4. Be selective. Only store what's genuinely useful for future conversations. Skip trivial small talk.

OUTPUT FORMAT (JSON ONLY):
{{
    "meta_prompt": "concise notes on how to best communicate with this user",
    "memories": {{
        "stable": [{{"content": "long-term fact or preference", "confidence": 0.9}}],
        "dynamic": [{{"content": "current goal, project, or situation", "confidence": 0.8}}],
        "pattern": [{{"content": "behavioral or communication pattern", "confidence": 0.7}}]
    }}
}}
"""

SUMMARY_PROMPT = """You are analyzing a conversation between a user and an AI assistant.
Generate a concise summary of the important points from this conversation.

Focus on:
- What the user wanted or was working on
- Any preferences, decisions, or goals mentioned
- Key information shared by either party
- Ongoing topics that might continue later

CONVERSATION:
{conversation_block}

Write a concise summary in 2-5 sentences. Focus only on meaningful content, skip greetings and small talk.
"""

async def extract_and_update_memories(user_id: int, conversation_messages: list, memory_manager: MemoryManager):
    """
    Analyzes a conversation segment and updates the memory and profile DB.
    Called during cooldown-based summarization, NOT per-message.
    """
    try:
        current_memories = memory_manager.get_user_memories(user_id)
        profile = memory_manager.get_user_profile(user_id)
        
        # Clean up timestamps for the prompt to keep it lightweight
        clean_memories = {
            m_type: [{"content": item["content"], "confidence": item["confidence"]} for item in items]
            for m_type, items in current_memories.items()
        }
        
        memories_str = json.dumps(clean_memories, indent=2)
        
        # Build the conversation block from the messages
        conversation_block = ""
        for msg in conversation_messages:
            role = "AI" if msg["role"] == "ai" else "User"
            conversation_block += f"{role}: {msg['content']}\n"
        
        prompt = EXTRACTOR_PROMPT.format(
            current_meta=profile.get("meta_prompt", ""),
            current_memories=memories_str,
            conversation_block=conversation_block
        )
        
        # Use the same LLM router to process the memory extraction
        response = await llm_router.get_response(
            user_message="Return the updated state in JSON format.",
            system_prompt=prompt
        )
        
        # Extract JSON from response (in case the model wraps it in markdown)
        json_match = re.search(r'\{.*\}', response, re.DOTALL)
        if json_match:
            parsed_json = json.loads(json_match.group())
            
            # Update memory types
            memories_only = parsed_json.get("memories", {})
            memory_manager.save_memories(user_id, memories_only)
            
            # Update adaptive style notes
            new_meta = parsed_json.get("meta_prompt", profile.get("meta_prompt"))
            memory_manager.update_user_profile(user_id, new_meta)
            
            logger.info(f"Successfully updated memories and profile for user {user_id}")
        else:
            logger.warning(f"Could not extract JSON from memory update response for user {user_id}. Response: {response}")
            
    except Exception as e:
        logger.error(f"Error extracting memories for user {user_id}: {e}")


SUMMARY_AND_TITLE_PROMPT = """You are analyzing a conversation between a user and an AI assistant.
Generate a concise summary of the important points from this conversation, and generate a short, descriptive title (3-5 words) that represents the main topic of the conversation.

Focus on:
- What the user wanted or was working on
- Any preferences, decisions, or goals mentioned
- Key information shared by either party
- Ongoing topics that might continue later

CONVERSATION:
{conversation_block}

Output your response strictly in the following JSON format:
{{
    "title": "short intelligent chat title",
    "summary": "concise 2-5 sentence summary of the conversation"
}}
"""

CONSOLIDATED_SUMMARY_PROMPT = """You are analyzing a conversation between a user and an AI assistant.
Your task is to merge, refine, and consolidate an existing summary of the earlier part of the conversation with a block of new messages that followed it. You must generate a single, unified, up-to-date summary.

CRITICAL INSTRUCTION:
- Preserve all relevant context, decisions, user preferences, facts, and other details from BOTH the previous summary and the new messages that may be useful in future conversations.
- Do NOT lose important context or memories. Ensure they survive across repeated summarization cycles.
- Discard unnecessary greetings, trivial small talk, or redundant explanations.
- Generate a short, descriptive title (3-5 words) that represents the overall topic.

PREVIOUS CONVERSATION SUMMARY:
{existing_summary}

NEW MESSAGES TO INCORPORATE:
{conversation_block}

Output your response strictly in the following JSON format:
{{
    "title": "short intelligent chat title",
    "summary": "unified, consolidated summary of the entire conversation including both previous context and new messages"
}}
"""


async def generate_conversation_summary(conversation_messages: list) -> str:
    """
    Generates a concise summary of a conversation segment.
    Returns the summary text.
    """
    try:
        conversation_block = ""
        for msg in conversation_messages:
            role = "AI" if msg["role"] == "ai" else "User"
            conversation_block += f"{role}: {msg['content']}\n"
        
        prompt = SUMMARY_PROMPT.format(conversation_block=conversation_block)
        
        summary = await llm_router.get_response(
            user_message="Summarize this conversation.",
            system_prompt=prompt
        )
        return summary.strip()
    except Exception as e:
        logger.error(f"Error generating conversation summary: {e}")
        return ""


async def generate_summary_and_title(conversation_messages: list, existing_summary: str = None) -> dict:
    """
    Generates both a concise summary and an intelligent title for a conversation segment,
    merging with any existing summary if provided.
    Returns a dict with 'summary' and 'title' keys.
    """
    try:
        conversation_block = ""
        for msg in conversation_messages:
            role = "AI" if msg["role"] == "ai" else "User"
            conversation_block += f"{role}: {msg['content']}\n"
        
        if existing_summary:
            prompt = CONSOLIDATED_SUMMARY_PROMPT.format(
                existing_summary=existing_summary,
                conversation_block=conversation_block
            )
        else:
            prompt = SUMMARY_AND_TITLE_PROMPT.format(conversation_block=conversation_block)
        
        response = await llm_router.get_response(
            user_message="Provide the JSON summary and title.",
            system_prompt=prompt
        )
        
        # Clean up response to find JSON content
        json_match = re.search(r'\{.*\}', response, re.DOTALL)
        if json_match:
            parsed = json.loads(json_match.group())
            return {
                "title": parsed.get("title", "Updated Chat Name").strip(),
                "summary": parsed.get("summary", "").strip()
            }
        else:
            logger.warning(f"Could not extract JSON from summary/title response: {response}")
            return {
                "title": "AI Mentoring Session",
                "summary": response.strip()
            }
    except Exception as e:
        logger.error(f"Error generating summary and title: {e}")
        return {
            "title": "AI Mentoring Session",
            "summary": "Failed to generate summary."
        }



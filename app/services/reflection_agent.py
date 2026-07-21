import json
import re
from app.services.router import llm_router
from app.config.settings import settings
from app.memory.memory_manager import MemoryManager
from app.utils.logger import get_logger

logger = get_logger(__name__)

REFLECTION_PROMPT = """You are the Senior Clinical Mentor & Cognitive Strategist in an AI mentoring loop.
Your job is to analyze the conversation segment to deduce the user's underlying psychological perspective, blind spots, emotional blockers, and execution patterns.

DO NOT summarize what happened. Look BETWEEN the lines to map their perspective.

Current Cognitive Profile:
- Mindset: {current_mindset}
- Capabilities: {current_capabilities}
- Cognitive Style: {current_style}
- Previous Coaching Strategy: {current_strategy}

Recent Conversation Block:
{conversation_block}

---

Instructions:
1. **Mindset Assessment**: Did the user exhibit fears, self-sabotaging patterns (e.g., perfectionism, avoidance), or shifts in perspective?
2. **Capabilities Assessment**: Identify their strengths (what they do better), emerging skills, and friction points (where they get stuck). Keep them concise.
3. **Cognitive Style**: Update the abstraction level (0.0 details-oriented syntax, to 1.0 abstract conceptual architecture), problem solving style, and motivation profile.
4. **Coaching Playbook Update**: Define a specific conversational strategy for the NEXT interaction (e.g., "Use Socratic inquiry to let them realize their time allocation," "Do not offer direct coding advice; ask them to outline their layout first," "Validate their frustration before pushing for execution").
5. **Structured Goals & Action Items**: Deduce if they committed to specific next steps. Output these as target checklist tasks. Do not duplicate existing goals.

OUTPUT FORMAT (JSON ONLY, no markdown wrappers, no backticks):
{{
    "mindset": "dynamic analysis of user's core beliefs and attitude changes",
    "capabilities": {{
        "strengths": ["Rapid prototyping", "System layout"],
        "emerging_skills": ["FastAPI routing"],
        "friction_points": ["Perfectionist procrastination", "Detail overwhelm"]
    }},
    "cognitive_style": {{
        "abstraction_level": 0.7,
        "problem_solving_style": "systemic planner" | "iterative builder" | "syntax-oriented",
        "motivation_profile": "curiosity-driven" | "execution-driven" | "challenge-driven"
    }},
    "coaching_strategy": "clear playbook guidelines for the AI Mentor in the next session",
    "life_balance": {{
        "Career": 75,
        "Health": 65,
        "Mindset": 80,
        "Habits": 60,
        "Relationships": 70
    }},
    "reflection_insights": ["breakthrough 1", "takeaway 2"],
    "probing_questions": ["question 1", "question 2"],
    "deduced_goals": [
        {{
            "title": "Clean database relationships",
            "category": "Career",
            "due_date": "2026-06-25",
            "checklist": ["Create schema", "Write migration code"]
        }}
    ]
}}
"""

async def analyze_mentee_progress(user_id: int, session_hash: str, conversation_messages: list, memory_manager: MemoryManager):
    """
    Asynchronously analyzes recent conversation history to profile the user's mindset,
    capabilities, and cognitive style, updating the database in the background.
    """
    if not conversation_messages:
        return
        
    try:
        logger.info(f"Running background cognitive reflection for user {user_id} on session {session_hash}...")
        
        # 1. Fetch current profile
        profile = memory_manager.get_cognitive_profile(user_id)
        current_mindset = profile.get("mindset", "")
        current_capabilities = profile.get("capabilities", "{}")
        current_style = profile.get("cognitive_style", "{}")
        current_strategy = profile.get("coaching_strategy", "")
        current_life_balance = profile.get("life_balance", '{"Career": 70, "Health": 65, "Mindset": 75, "Habits": 60, "Relationships": 70}')
        
        # 2. Build conversation block text
        conversation_block = ""
        for msg in conversation_messages:
            role = "AI" if msg["role"] == "ai" else "User"
            conversation_block += f"{role}: {msg['content']}\n"
            
        # 3. Format prompt
        prompt = REFLECTION_PROMPT.format(
            current_mindset=current_mindset,
            current_capabilities=current_capabilities,
            current_style=current_style,
            current_strategy=current_strategy,
            conversation_block=conversation_block
        )
        
        reasoning_models = [m.strip() for m in settings.REASONING_FALLBACK_MODELS.split(",") if m.strip()]
        
        # 4. Execute LLM call
        response = await llm_router.get_response(
            user_message="Analyze the conversation turn and output the updated profiling JSON.",
            system_prompt=prompt,
            chat_history=[],
            override_models=reasoning_models
        )
        
        # 5. Extract JSON
        cleaned_response = response.strip()
        if cleaned_response.startswith("```json"):
            cleaned_response = cleaned_response[7:-3].strip()
        elif cleaned_response.startswith("```"):
            cleaned_response = cleaned_response[3:-3].strip()
            
        json_match = re.search(r'\{.*\}', cleaned_response, re.DOTALL)
        if not json_match:
            logger.warning(f"Could not extract JSON from reflection agent response: {response}")
            return
            
        parsed = json.loads(json_match.group())
        
        # 6. Extract fields
        mindset = parsed.get("mindset", current_mindset)
        capabilities = json.dumps(parsed.get("capabilities", {}))
        cognitive_style = json.dumps(parsed.get("cognitive_style", {}))
        strategy = parsed.get("coaching_strategy", current_strategy)
        probing_questions = json.dumps(parsed.get("probing_questions", []))
        life_balance_raw = parsed.get("life_balance", None)
        life_balance = json.dumps(life_balance_raw) if life_balance_raw else current_life_balance
        
        # 7. Update user cognitive profile
        memory_manager.update_cognitive_profile(
            user_id=user_id,
            mindset=mindset,
            capabilities=capabilities,
            cognitive_style=cognitive_style,
            strategy=strategy,
            probing_questions=probing_questions,
            life_balance=life_balance
        )
        
        # 8. Save reflection logs
        insights = "\n".join(f"- {item}" for item in parsed.get("reflection_insights", []))
        if insights:
            memory_manager.add_mentor_reflection(
                user_id=user_id,
                session_hash=session_hash,
                key_insights=insights,
                mindset_analysis=mindset,
                coaching_playbook=strategy
            )
            
        # 9. Save deduced goals
        deduced_goals = parsed.get("deduced_goals", [])
        if deduced_goals:
            # Fetch current goals to avoid exact duplicates
            existing_goals = memory_manager.get_user_goals(user_id)
            existing_titles = {g["title"].lower() for g in existing_goals}
            
            for goal in deduced_goals:
                title = goal.get("title", "").strip()
                if not title or title.lower() in existing_titles:
                    continue
                    
                category = goal.get("category", "Personal")
                due_date = goal.get("due_date", "")
                checklist = goal.get("checklist", [])
                checklist_struct = [{"text": item, "done": False} for item in checklist]
                checklist_json = json.dumps(checklist_struct)
                
                memory_manager.add_user_goal(
                    user_id=user_id,
                    title=title,
                    category=category,
                    due_date=due_date,
                    progress=0.0,
                    checklist_json=checklist_json
                )
                
        logger.info(f"Successfully finished background cognitive reflection for user {user_id}")
        
    except Exception as e:
        logger.error(f"Failed background cognitive reflection for user {user_id}: {e}")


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

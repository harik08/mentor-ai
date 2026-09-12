import asyncio
import json
import re
import logging
from typing import Optional, Dict, Any, List
from app.services.router import llm_router
from app.config.settings import settings

logger = logging.getLogger(__name__)

# Patterns for simple messages that don't need deep cognitive analysis
SIMPLE_MESSAGE_PATTERNS = [
    r'^(hey|hi|hello|yo|sup|what\'?s? ?up|howdy|hola)[\.\!\?]*$',
    r'^(thanks|thank you|thx|ty|thank u|tysm|thanks a lot|appreciate it)[\.\!\?]*$',
    r'^(ok|okay|k|kk|okie|alright|aight|bet|copy|roger)[\.\!\?]*$',
    r'^(yes|yeah|yep|yup|ya|yea|ye|nah|no|nope|nay)[\.\!\?]*$',
    r'^(sure|cool|nice|great|awesome|dope|sweet|sick|lit|fire|based)[\.\!\?]*$',
    r'^(lol|haha|lmao|hehe|rofl|xd|😂|💀|😭|🔥)[\.\!\?]*$',
    r'^(got it|makes sense|i see|understood|noted|right|true|facts|fair)[\.\!\?]*$',
    r'^(bye|goodbye|good night|gn|cya|see ya|later|peace|take care)[\.\!\?]*$',
    r'^(hmm|hm|mhm|mmm|uh huh|ah|oh|ooh|wow|whoa|damn|bruh)[\.\!\?]*$',
    r'^(good morning|good evening|gm|morning)[\.\!\?]*$',
    r'^(idk|idc|nvm|nevermind|nothing|nm)[\.\!\?]*$',
]
SIMPLE_PATTERNS_COMPILED = [re.compile(p, re.IGNORECASE) for p in SIMPLE_MESSAGE_PATTERNS]

# Maximum word count for a message to be considered "simple"
MAX_SIMPLE_WORDS = 6

ANALYZER_PROMPT = """You are the cognitive engine of an AI mentor. Decide how the AI should respond based on the conversation state.

RESPONSE MODES:
- "active_listening": Mid-story. Be brief. Acknowledge emotion. No advice.
- "reflective_exploration": Thought complete but no advice asked. Reflect meaning. Ask ONE deep question.
- "contextual_coaching": Explicitly asking for guidance/advice. Acknowledge, then coach practically.
- "maieutic_exploration": User is lost/stuck ("I don't know"). Ask Socratic questions to unearth desire.
- "adaptive_clarification": Unclear what they want. Ask what support they need.
- "casual_chat": Small talk. Engage warmly.

PROTOCOL (Compliance/Demeanor):
- "enforcement": High discipline for procrastination/excuses.
- "standard": Normal operational mode.
- "recovery": Deep emotional distress or burnout.

TASK, DIRECTIVE, ACTION BRIDGE:
- `extracted_task`: ONLY if user EXPLICITLY asks to set a reminder or schedule a task (e.g. "remind me to...", "schedule X at 5pm"). Otherwise null.
- `extracted_directive`: ONLY if user EXPLICITLY agrees to or establishes an imperative rule/command for today. Otherwise null. Never infer from normal conversation.
- `suggested_action_bridge`: ONLY if user EXPLICITLY asks or agrees to commit to establishing a new goal. Otherwise null.

Output your analysis STRICTLY in this JSON format:
{
    "internal_thought": "brief 1-sentence reasoning for strategy",
    "emotional_intensity": "low", "medium", or "high",
    "conversational_trajectory": "opening", "deepening", "shifting_topic", "wrapping_up", or "escalating",
    "recommended_mode": "active_listening", "reflective_exploration", "contextual_coaching", "maieutic_exploration", "adaptive_clarification", or "casual_chat",
    "recommended_protocol": "enforcement", "standard", or "recovery",
    "mode_confidence": float between 0.0 and 1.0,
    "follow_up_focus": "short thread to pull on",
    "extracted_task": null OR { "title": "", "schedule_time": "YYYY-MM-DD HH:MM:SS", "cron_expression": "", "auto_execute": boolean },
    "extracted_directive": null OR { "directive": "" },
    "suggested_action_bridge": null OR { "suggested_goal_title": "", "category": "", "timeline": "short-term", "auto_execute": boolean }
}
"""

class CognitiveAnalyzer:
    @staticmethod
    def _extract_json(response_str: str) -> Optional[dict]:
        """Attempts direct JSON parsing, then substring extraction between first { and last }."""
        if not response_str:
            return None
        text = response_str.strip()
        if text.startswith("```json"):
            text = text[7:]
            if text.endswith("```"):
                text = text[:-3]
        elif text.startswith("```"):
            text = text[3:]
            if text.endswith("```"):
                text = text[:-3]
        text = text.strip()
        try:
            return json.loads(text)
        except Exception:
            first_idx = text.find("{")
            last_idx = text.rfind("}")
            if first_idx != -1 and last_idx != -1 and last_idx > first_idx:
                try:
                    return json.loads(text[first_idx:last_idx + 1])
                except Exception:
                    pass
        return None

    @staticmethod
    def _heuristic_state(user_text: str) -> dict:
        """Deterministic heuristic fallback state when LLM JSON parsing fails completely."""
        mode = "contextual_coaching" if "?" in user_text else "reflective_exploration"
        return {
            "internal_thought": f"Heuristic analysis applied for message (query check: {'yes' if '?' in user_text else 'no'}).",
            "emotional_intensity": "low",
            "conversational_trajectory": "opening",
            "recommended_mode": mode,
            "recommended_protocol": "standard",
            "mode_confidence": 0.5,
            "follow_up_focus": "",
            "extracted_task": None,
            "extracted_directive": None,
            "suggested_action_bridge": None
        }

    @staticmethod
    def should_skip_analysis(user_text: str, chat_history: list) -> bool:
        """
        Determines if a message is simple enough to skip the expensive 
        cognitive analysis LLM call. Returns True for casual/short messages.
        """
        text = user_text.strip()
        text_lower = text.lower()
        action_keywords = ["remind", "timer", "goal", "schedule", "calendar", "habit", "everyday", "daily", "alarm", "set "]
        if any(kw in text_lower for kw in action_keywords):
            return False

        # Check word count first
        if len(text.split()) > MAX_SIMPLE_WORDS:
            return False
        
        # Check against simple message patterns
        for pattern in SIMPLE_PATTERNS_COMPILED:
            if pattern.match(text):
                return True
        
        return False

    @staticmethod
    async def analyze_state(user_text: str, chat_history: list) -> dict:
        # Check if we can skip the expensive analysis for simple messages
        if CognitiveAnalyzer.should_skip_analysis(user_text, chat_history):
            logger.info(f"Simple message detected ('{user_text[:30]}'), skipping deep cognitive analysis.")
            return {
                "internal_thought": "Simple greeting/acknowledgment detected; using casual chat mode.",
                "emotional_intensity": "low",
                "conversational_trajectory": "opening",
                "recommended_mode": "casual_chat",
                "recommended_protocol": "standard",
                "mode_confidence": 0.95,
                "follow_up_focus": "",
                "extracted_task": None,
                "extracted_directive": None,
                "suggested_action_bridge": None
            }
        
        raw_response = None
        try:
            # Retrieve temporal context for analyzer
            temporal_text = ""
            try:
                from app.utils.temporal_context import get_temporal_summary
                last_msg_time = chat_history[-1].get("created_at") if chat_history else None
                temporal_text = get_temporal_summary(user_id=12345, last_message_time=last_msg_time) + "\n\n"
            except Exception as temp_err:
                logger.error(f"Failed to fetch temporal summary for cognitive analyzer: {temp_err}")
                
            history_text = "\n".join([f"{msg['role'].upper()}: {msg['content']}" for msg in chat_history[-6:]]) if chat_history else "No previous history in this session."
            
            # Truncate user_text for cognitive analysis so large messages don't overload context or slow down response
            truncated_user_text = user_text[:1000] if len(user_text) > 1000 else user_text
            user_message = f"{temporal_text}Recent History:\n{history_text}\n\nLatest User Message: {truncated_user_text}\n\nProvide the JSON analysis."
            
            reasoning_models = [m.strip() for m in settings.REASONING_FALLBACK_MODELS.split(",") if m.strip()]
            
            raw_response = await asyncio.wait_for(
                llm_router.get_response(
                    user_message=user_message,
                    system_prompt=ANALYZER_PROMPT,
                    chat_history=[],
                    override_models=reasoning_models,
                    response_format={"type": "json_object"}
                ),
                timeout=8.0
            )
            
            analysis = CognitiveAnalyzer._extract_json(raw_response)
            if not analysis:
                logger.warning(f"JSON extraction failed for raw response: {raw_response[:100]}. Using heuristic fallback.")
                return CognitiveAnalyzer._heuristic_state(user_text)
            
            # Enforce adaptive_clarification when confidence is too low
            mode_confidence = analysis.get("mode_confidence", 0.8)
            if mode_confidence < 0.6 and analysis.get("recommended_mode") != "casual_chat":
                analysis["recommended_mode"] = "adaptive_clarification"

            # Rule-first protocol override (P10 / §8.3)
            emotional_intensity = analysis.get("emotional_intensity", "low")
            if emotional_intensity == "high":
                analysis["recommended_protocol"] = "recovery"
            
            return analysis
        except Exception as e:
            logger.error(f"Failed cognitive analysis: {e}. Raw response: {raw_response}")
            return CognitiveAnalyzer._heuristic_state(user_text)

    @staticmethod
    def select_protocol(compliance_7d: Optional[float], repeated_failures_count: int, emotional_intensity: str = "low") -> str:
        """
        Pure rule-first protocol selector (§8.3):
        - Emotional intensity 'high' -> 'recovery' (always wins)
        - compliance_7d < 0.4 and repeated_failures_count >= 1 -> 'enforcement'
        - otherwise -> 'standard'
        """
        if emotional_intensity == "high":
            return "recovery"
        if compliance_7d is not None and compliance_7d < 0.4 and repeated_failures_count >= 1:
            return "enforcement"
        return "standard"

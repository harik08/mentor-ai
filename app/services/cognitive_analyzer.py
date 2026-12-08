import asyncio
import json
import re
import logging
from typing import Optional, Dict, Any, List
from app.services.router import llm_router
from app.config.settings import settings

logger = logging.getLogger(__name__)

ANALYZER_PROMPT = """You are the cognitive engine of an AI mentor. Decide how the AI should respond based on the conversation state.

RESPONSE MODES:
- "adaptive": A direct answer or flexible mentoring; do not force a question or a plan.
- "active_listening": Mid-story. Be brief. Acknowledge emotion. No advice.
- "reflective_exploration": Consider a useful reflection or question, without withholding requested information.
- "contextual_coaching": Explicitly asking for guidance/advice. Acknowledge, then coach practically.
- "maieutic_exploration": A purposeful question may help with uncertainty; do not replace factual answers with questioning.
- "adaptive_clarification": Unclear what they want. Ask what support they need.
- "casual_chat": Small talk. Engage warmly.

PROTOCOL (Compliance/Demeanor):
- "enforcement": Firmer, respectful accountability only for confirmed avoidance; do not infer laziness from uncertainty.
- "standard": Normal operational mode.
- "recovery": Deep emotional distress or burnout.

TASK, DIRECTIVE, ACTION BRIDGE:
- `extracted_task`: A requested reminder, or a useful reminder proposal with a concrete date/time. Missing time: null; ask for the time in the reply. Never invent a time.
- `extracted_directive`: ONLY if user EXPLICITLY agrees to or establishes an imperative rule/command for today. Otherwise null. Never infer from normal conversation.
- `suggested_action_bridge`: A requested goal, or an occasional relevant goal/commitment proposal. Do not turn ordinary questions or venting into tasks. Inferred commitments belong here, never as assigned directives.
- `auto_execute`: true ONLY for a clear instruction to CREATE this action in the latest message. Wishes, mentions, hypotheticals, quoted examples, negation, and vague agreement are false. For true, `request_quote` must copy the latest user's actual instruction verbatim. Otherwise request_quote is empty. Never report execution results; the server does that.

Output your analysis STRICTLY in this JSON format:
{
    "internal_thought": "brief 1-sentence reasoning for strategy",
    "emotional_intensity": "low", "medium", or "high",
    "conversational_trajectory": "opening", "deepening", "shifting_topic", "wrapping_up", or "escalating",
    "recommended_mode": "adaptive", "active_listening", "reflective_exploration", "contextual_coaching", "maieutic_exploration", "adaptive_clarification", or "casual_chat",
    "recommended_protocol": "enforcement", "standard", or "recovery",
    "mode_confidence": float between 0.0 and 1.0,
    "follow_up_focus": "short thread to pull on",
    "extracted_task": null OR { "title": "", "schedule_time": "YYYY-MM-DD HH:MM:SS", "cron_expression": "", "auto_execute": boolean, "request_quote": "" },
    "extracted_directive": null OR { "directive": "", "auto_execute": boolean, "request_quote": "" },
    "suggested_action_bridge": null OR { "suggested_goal_title": "", "category": "", "timeline": "short-term", "auto_execute": boolean, "request_quote": "" }
}
"""


_ACTION_HINT = re.compile(
    r"\b(?:remind(?:er|ers)?|alarm|schedule|goals?|commitments?|rules?|directives?)\b", re.IGNORECASE)


_AGREEMENT = re.compile(
    r"^\W*(?:yes|yeah|yep|yup|sure|ok(?:ay)?|please|do it|go ahead|sounds good|that works|set it)\b", re.IGNORECASE)


def accepts_reminder_offer(user_text: str, chat_history: list) -> bool:
    """True when the owner says yes to a reminder the mentor just offered."""
    last = next((m for m in reversed(chat_history or []) if m.get("role") in ("ai", "assistant")), None)
    return bool(last and re.search(r"\bremind", last.get("content", ""), re.IGNORECASE)
                and _AGREEMENT.match((user_text or "").strip()))


def needs_action_analysis(user_text: str) -> bool:
    """Only messages that mention a reminder, goal or rule need the extra analysis call.

    Ordinary conversation skips it so the reply starts immediately; the mentor
    prompt already adapts tone on its own.
    """
    return bool(_ACTION_HINT.search(user_text or ""))


def prepare_actions(state: dict, user_text: str, accepted_offer: str = "") -> None:
    """Treat model output as proposals; only grounded creation requests may execute."""
    # ponytail: conservative English request gate; ambiguous wording uses approval cards.
    prefix = r"^(?:(?:please|can you|could you|would you|i want you to|i'd like you to)\s+)*"
    patterns = {
        "extracted_task": prefix + r"(?:remind me\s+(?:to|about|at|on|in|tomorrow|tonight|next|this|every)\b|(?:set|create|add)\s+(?:a\s+|an\s+|the\s+|my\s+)?(?:reminder|alarm|task)\b|schedule\s+\S+)",
        "suggested_action_bridge": prefix + r"(?:add|create|set|save|establish)\s+(?:(?:a|an|the|my|new)\s+)*(?:goal|commitment)\b",
        "extracted_directive": prefix + r"(?:add|create|set|save|establish)\s+(?:(?:a|an|the|my|new)\s+)*(?:rule|directive)\b",
    }
    fields = {
        "extracted_task": ("title", "description", "schedule_time", "cron_expression"),
        "suggested_action_bridge": ("suggested_goal_title", "category", "timeline", "core_desire"),
        "extracted_directive": ("directive",),
    }
    text = user_text.strip()
    for key, allowed in fields.items():
        raw = state.get(key)
        if not isinstance(raw, dict) or not isinstance(raw.get(allowed[0]), str) or not raw[allowed[0]].strip():
            state[key] = None
            continue
        action = {field: raw[field].strip() for field in allowed if isinstance(raw.get(field), str)}
        quote = raw.get("request_quote")
        action["auto_execute"] = bool(
            raw.get("auto_execute") is True and isinstance(quote, str) and quote.strip()
            and text.startswith(quote.strip()) and re.match(patterns[key], quote.strip(), re.IGNORECASE)
        )
        action["auto_executed"] = False
        if key == "extracted_task":
            # A bare "remind me to stretch" cannot authorize an invented schedule.
            has_time = re.search(r"\b(?:tomorrow|tonight|today|next|every|daily|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b|\b(?:at|in|on)\s+(?:\d|an?\s+(?:hour|minute|day))|\b\d+(?::\d+)?\s*(?:am|pm|minutes?|hours?|days?)\b|\b\d{4}-\d{2}-\d{2}\b", text, re.IGNORECASE)
            # A time named in an offer the owner just accepted counts; it still needs their tap to save.
            if not (has_time or accepted_offer) or not action.get("schedule_time"):
                state[key] = None
                continue
        if key == "extracted_directive" and not action["auto_execute"]:
            state[key] = None
            continue
        if key == "suggested_action_bridge":
            action["status"] = "pending"
        state[key] = action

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
        """Leave response judgment to the mentor if analysis is unavailable."""
        return {
            "internal_thought": "Analysis unavailable; respond to the actual request using the conversation.",
            "emotional_intensity": "low",
            "conversational_trajectory": "opening",
            "recommended_mode": "adaptive",
            "recommended_protocol": "standard",
            "mode_confidence": 0.0,
            "follow_up_focus": "",
            "extracted_task": None,
            "extracted_directive": None,
            "suggested_action_bridge": None
        }

    @staticmethod
    def conversation_state() -> dict:
        """State for ordinary conversation, where no separate analysis call is made."""
        state = CognitiveAnalyzer._heuristic_state("")
        state["internal_thought"] = (
            "Understand the whole message first and answer every question they asked. If they are sharing something "
            "hard or feel unwell, take that seriously first. Give real insight, then lead with a clear recommendation "
            "and the next step."
        )
        return state

    @staticmethod
    async def analyze_state(user_text: str, chat_history: list, temporal_context: str = "") -> dict:
        # The owner chose a separate analysis before every reply, including greetings.
        raw_response = None
        try:
            temporal_text = temporal_context + "\n\n" if temporal_context else ""
            history_text = "\n".join([f"{msg['role'].upper()}: {msg['content']}" for msg in chat_history[-6:]]) if chat_history else "No previous history in this session."
            
            user_message = f"{temporal_text}Recent History:\n{history_text}\n\nLatest User Message: {user_text}\n\nProvide the JSON analysis."
            
            reasoning_models = [m.strip() for m in settings.REASONING_FALLBACK_MODELS.split(",") if m.strip()]
            
            raw_response = await asyncio.wait_for(
                llm_router.get_response(
                    user_message=user_message,
                    system_prompt=ANALYZER_PROMPT,
                    chat_history=[],
                    override_models=reasoning_models,
                    response_format={"type": "json_object"},
                    temperature=settings.ANALYZER_TEMPERATURE,
                    max_tokens=settings.ANALYZER_MAX_TOKENS
                ),
                timeout=8.0
            )
            
            analysis = CognitiveAnalyzer._extract_json(raw_response)
            if not isinstance(analysis, dict) or not analysis:
                logger.warning("Invalid cognitive analysis JSON; using adaptive fallback.")
                return CognitiveAnalyzer._heuristic_state(user_text)
            
            # Uncertainty must not turn every reply into a clarification question.
            mode_confidence = analysis.get("mode_confidence", 0.8)
            if mode_confidence < 0.6 and analysis.get("recommended_mode") != "casual_chat":
                analysis["recommended_mode"] = "adaptive"

            # Rule-first protocol override (P10 / §8.3)
            emotional_intensity = analysis.get("emotional_intensity", "low")
            if emotional_intensity == "high":
                analysis["recommended_protocol"] = "recovery"
            
            return analysis
        except Exception as e:
            logger.warning("Cognitive analysis failed (%s); using adaptive fallback.", type(e).__name__)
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

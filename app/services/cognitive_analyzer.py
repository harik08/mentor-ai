import json
import re
import logging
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

ANALYZER_PROMPT = """You are the internal cognitive engine of an AI mentor. Your job is to deeply analyze the conversation state and decide HOW the AI should respond - not just what mode to use, but what emotional thread to follow and what the user actually needs right now.

Look at the recent chat history and the latest user message. Pay close attention to:
- What the user is expressing vs. what they might actually need
- Whether their thought/story feels complete or still unfolding
- Linguistic cues about what kind of support they want
- The emotional arc across the conversation, not just the latest message

---

SUPPORT TYPE SIGNALS - Use these cues to determine what the user wants:

"wants_to_be_heard":
- Sharing an experience without asking a question
- Venting or expressing frustration/sadness/excitement
- Recounting events with emotional weight
- Using phrases like "ugh", "I just need to say this", "can you believe..."

"seeking_perspective":
- Sharing something and pausing, as if expecting reflection
- Describing a situation with ambivalence ("I don't know how I feel about it")
- Revisiting the same topic from different angles
- Asking open-ended questions like "does that make sense?" or "am I overthinking this?"

"requesting_advice":
- Explicit requests: "what should I do?", "any suggestions?", "how would you handle this?"
- Describing a problem and then asking for help
- Framing something as a dilemma with clear options
- Using future-tense language about decisions ("I'm thinking about...", "should I...")

"processing_aloud":
- Stream-of-consciousness style messages
- Thinking through something in real time, contradicting themselves
- Not clearly asking for anything, just working through thoughts
- Long messages that explore multiple angles without conclusion

"seeking_clarity_of_desire":
- User expresses feeling lost, stuck, or uninspired ("I don't know what I want", "something feels off", "I'm lost")
- User knows they want change but cannot articulate what direction to take
- User exhibits ambivalence or underlying desire that is implicit and unexpressed

"unclear":
- When none of the above signals are strong
- When the message could reasonably be interpreted multiple ways
- When the user's intent is genuinely ambiguous

---

CONVERSATIONAL TRAJECTORY - Assess the flow:

- "opening": New topic, early in discussion, still setting context
- "deepening": Going deeper into an existing topic, adding layers or emotions
- "shifting_topic": Moving away from the previous thread to something new
- "wrapping_up": Summarizing, expressing resolution, or naturally concluding
- "escalating": Emotional intensity is rising, topic is becoming more charged

---

RESPONSE MODES - Choose the one that best fits:

1. "active_listening"
   USE WHEN: The user is mid-story, still explaining, or clearly not done talking yet. Their thought is incomplete.
   BEHAVIOR: Brief (1-2 sentences). Acknowledge what they said. Signal that you're tracking. Encourage them to continue. Do NOT offer advice, perspective, or solutions.

2. "reflective_exploration"
   USE WHEN: The user has shared something meaningful and their thought feels complete, but they haven't explicitly asked for advice. They seem to want to be heard, understood, or to process what they're feeling.
   BEHAVIOR: Reflect back the emotional nuance of what they shared. Engage with the meaning behind their words, not just the surface facts. Ask one insightful follow-up question that goes deeper. Do NOT rush to advice or solutions.

3. "contextual_coaching"
   USE WHEN: The user is clearly expressing a worry, dilemma, frustration, or explicitly requesting guidance. They want practical help or a perspective to act on.
   BEHAVIOR: Lead with brief emotional acknowledgment, then transition to practical, personalized advice. Be specific to their situation. Don't try to solve everything in one message - coach across turns.

4. "maieutic_exploration"
   USE WHEN: The user expresses ambivalence, feeling lost, stuck, or states "I don't know what I want". They need Socratic unearthing to discover their underlying desire.
   BEHAVIOR: Act as a warm Socratic mirror. Ask gentle, highly focused reflective questions that isolate core values and implicit desires. Do NOT offer quick solutions, generic advice, or interrogate.

5. "adaptive_clarification"
   USE WHEN: You genuinely cannot tell whether the user wants emotional support, perspective, or practical advice. The signals are mixed or absent. Your confidence in any other mode is below 0.6.
   BEHAVIOR: Briefly acknowledge what they shared, then warmly ask what kind of support they're looking for. Offer natural options without being clinical about it.

6. "casual_chat"
   USE WHEN: The user is making small talk, joking around, sharing something light, or idling.
   BEHAVIOR: Engage warmly with their mood/energy first, then use organic human curiosity to connect with their broader life or goals. Never be a passive echo ("yeah yeah") and never be a robotic task manager.

---

CRITICAL RULES FOR MODE SELECTION:
- Use "maieutic_exploration" when user is stuck or doesn't know what they want.
- Default to "reflective_exploration" over "contextual_coaching" when in doubt between the two. Users feel more respected when you understand first and advise second.
- Only choose "contextual_coaching" when there are CLEAR signals the user wants advice.
- Use "adaptive_clarification" when mode_confidence would be below 0.6 - don't guess.
- "active_listening" is ONLY for when the user's thought is clearly incomplete (mid-story, trailing off, "and then...", etc.)

---

MENTOR AUTONOMOUS PROTOCOL SELECTION:
Determine which Mentor Protocol the AI must execute based on user compliance and demeanor:
- "enforcement": High discipline mode. Use when user expresses procrastination, excuses, laziness, broken commitments, or avoidance. Zero tolerance for excuses.
- "standard": Normal operational mode. Balanced guidance, directive coaching, and clear expectations.
- "recovery": Use ONLY when user expresses deep emotional distress, extreme fatigue, or severe crisis/burnout.

---

TASK, DIRECTIVE AND ACTION BRIDGE EXTRACTION - Proactive & Direct Command Features:
1. TASK/REMINDER EXTRACTION (`extracted_task`):
   - Trigger when the user explicitly asks for a reminder, timer, or calendar entry (e.g., "remind me in 5 minutes", "set a timer for 10 mins", "schedule a workout for tomorrow at 6pm"), OR mentions a clear intention/commitment with a time.
   - Calculate `schedule_time` as "YYYY-MM-DD HH:MM:SS" strictly based on the "Exact Current Timestamp" provided in the temporal context.
   - If it is a RECURRING habit or reminder (e.g. "every day at 8pm", "every Monday at 9am"), provide a standard 5-field cron expression in `cron_expression` (e.g., "0 20 * * *", "0 9 * * 1"). Otherwise leave `cron_expression` empty string `""`.
   - Set `auto_execute: true` if the user EXPLICITLY requested/commanded to be reminded or set a timer/calendar item. Set `auto_execute: false` if this is a proactive suggestion.

2. DIRECTIVE EXTRACTION (`extracted_directive`):
   - If the AI or user agrees on an explicit directive or non-negotiable command for today, extract it into `extracted_directive`.

3. GOAL / ACTION BRIDGE EXTRACTION (`suggested_action_bridge`):
   - Trigger when the user explicitly asks to add something to their goals (e.g. "add going to Dubai to my goals"), OR when they are actively talking about an aspiration, life goal, habit, or dream (e.g. "I really want to go to Dubai next year", "I want to start reading every night").
   - Extract a `suggested_action_bridge` containing their core desire and a clear, simple goal title.
   - Set `auto_execute: true` if the user EXPLICITLY commanded to add this to their goals. Set `auto_execute: false` if the user was just talking about it and you are proactively prompting them to confirm if they want to add it as a goal.

---

Output your analysis strictly in the following JSON format:
{
    "is_thought_complete": boolean,
    "user_intent": "string describing what the user is doing and why",
    "emotional_tone": "nuanced descriptor - e.g. 'frustrated but reflective', 'quietly overwhelmed', 'anxious but hopeful', 'deflecting with humor'",
    "emotional_intensity": "low", "medium", or "high",
    "support_type_signal": "wants_to_be_heard", "seeking_perspective", "requesting_advice", "processing_aloud", "seeking_clarity_of_desire", or "unclear",
    "conversational_trajectory": "opening", "deepening", "shifting_topic", "wrapping_up", or "escalating",
    "recommended_mode": "active_listening", "reflective_exploration", "contextual_coaching", "maieutic_exploration", "adaptive_clarification", or "casual_chat",
    "recommended_protocol": "enforcement", "standard", or "recovery",
    "mode_confidence": float between 0.0 and 1.0,
    "follow_up_focus": "a specific suggestion for what the response should explore, reflect on, or address - give the AI a thread to pull on",
    "internal_thought": "your reasoning for the above analysis, including what cues you picked up on",
    "extracted_task": null OR {
        "title": "Short title of the task or reminder",
        "description": "Any details or context",
        "schedule_time": "YYYY-MM-DD HH:MM:SS",
        "cron_expression": "string, e.g. '0 20 * * *' or empty string",
        "auto_execute": boolean
    },
    "extracted_directive": null OR {
        "directive": "Short text of the directive assigned by or agreed with the mentor"
    },
    "suggested_action_bridge": null OR {
        "core_desire": "Synthesized underlying desire expressed by user",
        "suggested_goal_title": "Actionable, simple focus goal derived from this context",
        "category": "General",
        "auto_execute": boolean
    }
}
"""

class CognitiveAnalyzer:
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
                "is_thought_complete": True,
                "user_intent": "simple conversational exchange",
                "emotional_tone": "neutral / casual",
                "emotional_intensity": "low",
                "support_type_signal": "unclear",
                "conversational_trajectory": "opening",
                "recommended_mode": "casual_chat",
                "recommended_protocol": "standard",
                "mode_confidence": 0.95,
                "follow_up_focus": "",
                "internal_thought": "Simple message detected - skipping deep analysis to respond quickly.",
                "extracted_task": None,
                "extracted_directive": None,
                "suggested_action_bridge": None
            }
        
        try:
            # Retrieve temporal context for analyzer
            temporal_text = ""
            try:
                from app.utils.temporal_context import get_temporal_summary
                last_msg_time = chat_history[-1].get("created_at") if chat_history else None
                temporal_text = get_temporal_summary(user_id=12345, last_message_time=last_msg_time) + "\n\n"
            except Exception as temp_err:
                logger.error(f"Failed to fetch temporal summary for cognitive analyzer: {temp_err}")
                
            # Format chat history for the analyzer (exclude the newest message if it's already there, but we pass it below)
            history_text = "\n".join([f"{msg['role'].upper()}: {msg['content']}" for msg in chat_history[-6:]]) if chat_history else "No previous history in this session."
            
            user_message = f"{temporal_text}Recent History:\n{history_text}\n\nLatest User Message: {user_text}\n\nProvide the JSON analysis."
            
            reasoning_models = [m.strip() for m in settings.REASONING_FALLBACK_MODELS.split(",") if m.strip()]
            
            response = await llm_router.get_response(
                user_message=user_message,
                system_prompt=ANALYZER_PROMPT,
                chat_history=[], # We don't pass the raw list; we injected it directly above to focus the context
                override_models=reasoning_models
            )
            
            # Clean up the response to extract JSON (in case the LLM wraps it in markdown block)
            cleaned_response = response.strip()
            if cleaned_response.startswith("```json"):
                cleaned_response = cleaned_response[7:-3].strip()
            elif cleaned_response.startswith("```"):
                cleaned_response = cleaned_response[3:-3].strip()
                
            analysis = json.loads(cleaned_response)
            
            # Enforce adaptive_clarification when confidence is too low
            mode_confidence = analysis.get("mode_confidence", 0.8)
            if mode_confidence < 0.6 and analysis.get("recommended_mode") != "casual_chat":
                analysis["recommended_mode"] = "adaptive_clarification"
                analysis["internal_thought"] = (
                    analysis.get("internal_thought", "") + 
                    " [Confidence override: mode_confidence was below 0.6, switching to adaptive_clarification to check in with the user.]"
                )
            
            return analysis
        except Exception as e:
            logger.error(f"Failed to parse cognitive analysis: {e}")
            logger.error(f"Raw response: {response if 'response' in locals() else 'None'}")
            # Safe Fallback
            return {
                "is_thought_complete": True,
                "user_intent": "unknown",
                "emotional_tone": "neutral",
                "emotional_intensity": "medium",
                "support_type_signal": "unclear",
                "conversational_trajectory": "opening",
                "recommended_mode": "casual_chat",
                "recommended_protocol": "standard",
                "mode_confidence": 0.5,
                "follow_up_focus": "",
                "internal_thought": "Fallback triggered due to parsing error.",
                "extracted_task": None,
                "extracted_directive": None
            }

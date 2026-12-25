"""The read-through: before the mentor answers a longer message, one call to the normal (non-thinking)
model reads it carefully and plans the reply. This is the app's own reasoning step, so no paid
thinking model is needed.

Long messages are usually voice transcripts: rambling, repeated words, self-corrections, several
topics and questions mixed together. A single reply call tends to skim them, pick one thread and
miss the rest. This pass untangles the message into private notes (what happened, how they feel,
what is really going on, every question they asked) that the reply is written from.

Short messages skip it. It has a timeout and returns "" on any failure, so the reply never waits
on it for long and never breaks because of it.
"""
import asyncio
from typing import Optional

from app.config.settings import settings
from app.services.router import llm_router
from app.utils.logger import get_logger

logger = get_logger(__name__)

MIN_WORDS = 40
READ_TIMEOUT_SECONDS = 45.0      # the owner prefers a careful read over a fast one
MAX_MESSAGE_CHARS = 12000
MAX_PORTRAIT_CHARS = 3000
MAX_NOTES_CHARS = 6000

READER_PROMPT = """You help a personal mentor understand a message from the one person it mentors. The message is often a voice transcript: rambling, repeated words, half sentences, self-corrections ("I worked... I mean I wasn't... yeah I was"). Read it the way a close friend who knows them would, and write private notes the mentor will reply from. The person never sees these notes.

Write plain text with exactly these headings, each followed by short bullet points:

WHAT HAPPENED: their day or situation as a clean, accurate timeline, in order. Resolve self-corrections to what they finally meant. Keep concrete details (times, people, pets, places, plans).
HOW THEY ARE: their mood and energy in their own words where possible, including physical state (tired, unwell). Note anything said in passing that matters.
WHAT IS REALLY GOING ON: your read of the deeper issue, the pattern or tension underneath (for example being busy versus finishing, doing what they must versus what they want). Connect it to what you know about them below when it truly fits. Mark it as your read; do not state guesses as facts.
THEIR QUESTIONS: every direct or implied question or request they made, one per bullet, in plain words. Include questions buried mid-ramble. Write "none" if there are none.
LOOSE ENDS: plans, commitments or earlier steps they mentioned (done, missed, upcoming).
CARE FLAGS: illness, exhaustion, distress, risk, or "none".
REPLY PLAN: think like a wise mentor deciding how to answer this exact message, then plan it (do not write it):
- What they most need right now (to be heard, an answer, a reality check, a push, rest) and why.
- The one insight that would help most: something true and specific they have not said to themselves.
- How each item under THEIR QUESTIONS should be answered, in a few words each.
- The direction to end on: one concrete step and when, or none if the moment calls for rest.
- Tone and length: short and quiet, or full and thorough, and why that fits.

Do not write the reply itself. Do not invent anything they did not say.
Use the time given with their message to place "today", "tonight", "yesterday" and "tomorrow" on the right day, and to notice what has changed since they last wrote.

WHAT YOU KNOW ABOUT THEM:
{portrait}"""


def needs_read(text: str) -> bool:
    return len((text or "").split()) >= MIN_WORDS


async def read_message(text: str, portrait_text: str = "", last_reply: str = "", time_context: str = "") -> str:
    """Private notes on a long message, or '' when it is short or the read fails."""
    if not needs_read(text):
        return ""
    models = [m.strip() for m in settings.REASONING_FALLBACK_MODELS.split(",") if m.strip()]
    message = text[:MAX_MESSAGE_CHARS]
    if last_reply:
        message = f"(The mentor's previous reply, for context: {last_reply[-800:]})\n\nTHEIR MESSAGE:\n{message}"
    if time_context:
        message = f"{time_context}\n\n{message}"
    try:
        raw = await asyncio.wait_for(
            llm_router.get_response(
                user_message=message,
                system_prompt=READER_PROMPT.format(portrait=(portrait_text or "(nothing yet)")[:MAX_PORTRAIT_CHARS]),
                chat_history=[], override_models=models, temperature=0.3, max_tokens=1600),
            timeout=READ_TIMEOUT_SECONDS)
    except Exception as error:
        logger.info("read-through skipped: %s", type(error).__name__)
        return ""
    notes = str(raw or "").strip()
    return notes[:MAX_NOTES_CHARS]


def format_notes(notes: str) -> Optional[str]:
    if not notes:
        return None
    return ("[YOUR CAREFUL READ OF THEIR MESSAGE — private notes, never quote or mention them]\n" + notes +
            "\nWrite your reply from this understanding and follow the REPLY PLAN unless the conversation clearly "
            "calls for otherwise. Every item under THEIR QUESTIONS must get a real answer in your reply.")

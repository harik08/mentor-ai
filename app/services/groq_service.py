# pyrefly: ignore [missing-import]
import httpx
from app.config.settings import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

GROQ_TRANSCRIPTION_URL = "https://api.groq.com/openai/v1/audio/transcriptions"


class GroqService:
    """
    Handles audio transcription via Groq's Whisper Speech-to-Text API.
    Uses the OpenAI-compatible transcription endpoint.
    """

    def __init__(self):
        self.api_key = settings.GROQ_API_KEY
        self.model = settings.GROQ_AUDIO_MODEL

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        filename: str = "recording.webm",
        language: str | None = None,
        prompt: str | None = None,
    ) -> dict:
        """
        Sends an audio file to Groq's transcription endpoint and returns
        the transcription result.

        Args:
            audio_bytes: Raw bytes of the audio file.
            filename: Original filename (used by Groq to detect format).
            language: Optional ISO-639-1 language code (e.g. 'en').
            prompt: Optional prompt to guide transcription style/spelling.

        Returns:
            dict with 'text' key containing the transcription, or 'error' on failure.
        """
        if not self.api_key or self.api_key == "your_groq_api_key_here":
            logger.error("GROQ_API_KEY is not configured.")
            return {"error": "Groq API key is not configured. Please set GROQ_API_KEY in your .env file."}

        headers = {
            "Authorization": f"Bearer {self.api_key}",
        }

        # Build multipart form data
        files = {
            "file": (filename, audio_bytes),
        }
        data = {
            "model": self.model,
            "response_format": "json",
            "temperature": "0",
        }

        if language:
            data["language"] = language
        if prompt:
            data["prompt"] = prompt

        try:
            logger.info(f"Sending audio to Groq for transcription (model={self.model}, file={filename}, size={len(audio_bytes)} bytes)")

            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    GROQ_TRANSCRIPTION_URL,
                    headers=headers,
                    files=files,
                    data=data,
                )

            if response.status_code == 200:
                result = response.json()
                text = result.get("text", "")
                logger.info(f"Transcription successful: {len(text)} characters")
                return {"text": text}
            else:
                error_detail = response.text
                logger.error(f"Groq API error {response.status_code}: {error_detail}")
                return {"error": f"Groq API returned status {response.status_code}: {error_detail}"}

        except httpx.TimeoutException:
            logger.error("Groq transcription request timed out.")
            return {"error": "Transcription request timed out. Please try a shorter recording."}
        except Exception as e:
            logger.error(f"Unexpected error during transcription: {e}")
            return {"error": f"Transcription failed: {str(e)}"}


# Singleton instance
groq_service = GroqService()

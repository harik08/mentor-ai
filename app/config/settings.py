import os
from pathlib import Path
from pydantic_settings import BaseSettings
from typing import Optional
from app.utils.logger import get_logger

logger = get_logger(__name__)

ENV_PATH = Path(__file__).resolve().parent.parent.parent / ".env"

class Settings(BaseSettings):
    OPENROUTER_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    MODEL_PROVIDER: str = "gemini"
    DEFAULT_MODEL: str = "gemini/gemini-3.5-flash"
    FALLBACK_MODELS: str = "gemini/gemini-2.5-flash,gemini/gemini-3-flash,gemini/gemini-2.5-flash-lite,gemini/gemini-3.5-flash,gemini/gemini-3.1-flash-lite"
    REASONING_FALLBACK_MODELS: str = "gemini/gemini-2.5-flash-lite,gemini/gemini-3.5-flash,gemini/gemini-3-flash,gemini/gemini-3.1-flash-lite"
    RESPONSE_FALLBACK_MODELS: str = "gemini/gemini-2.5-flash,gemini/gemini-3-flash,gemini/gemini-3.5-flash,gemini/gemini-3.1-flash-lite"
    TEMPERATURE: float = 0.9
    TOP_P: float = 0.95
    MAX_TOKENS: Optional[int] = None
    ACTIVE_SESSION_SUMMARIZATION_THRESHOLD: int = 30
    MIN_COOLDOWN_MESSAGES: int = 5
    GROQ_API_KEY: str = ""
    GROQ_AUDIO_MODEL: str = "whisper-large-v3-turbo"
    VAPID_PUBLIC_KEY: str = ""
    VAPID_PRIVATE_KEY: str = ""
    VAPID_SUBJECT: str = "mailto:example@example.com"
    class Config:
        env_file = str(ENV_PATH) if ENV_PATH.exists() else ".env"
        extra = "ignore"

settings = Settings()

def get_vapid_credentials() -> dict:
    """Retrieves VAPID credentials with multi-layer fallback strategy."""
    pub_key = settings.VAPID_PUBLIC_KEY or os.getenv("VAPID_PUBLIC_KEY", "")
    priv_key = settings.VAPID_PRIVATE_KEY or os.getenv("VAPID_PRIVATE_KEY", "")
    subject = settings.VAPID_SUBJECT or os.getenv("VAPID_SUBJECT", "mailto:example@example.com")
    
    if not pub_key or not priv_key:
        possible_paths = [
            ENV_PATH,
            Path(".env"),
            Path(__file__).resolve().parent.parent / ".env"
        ]
        for env_file in possible_paths:
            if env_file.exists():
                try:
                    with open(env_file, "r", encoding="utf-8") as f:
                        for line in f:
                            clean_line = line.strip()
                            if clean_line.startswith("VAPID_PUBLIC_KEY=") and not pub_key:
                                pub_key = clean_line.split("=", 1)[1].strip("\"' ")
                            elif clean_line.startswith("VAPID_PRIVATE_KEY=") and not priv_key:
                                priv_key = clean_line.split("=", 1)[1].strip("\"' ")
                            elif clean_line.startswith("VAPID_SUBJECT=") and (not subject or subject == "mailto:example@example.com"):
                                subject = clean_line.split("=", 1)[1].strip("\"' ")
                except Exception as err:
                    logger.error(f"Error reading env file {env_file}: {err}")
            if pub_key and priv_key:
                break
                
    return {
        "public_key": pub_key,
        "private_key": priv_key,
        "subject": subject
    }

if not settings.VAPID_PUBLIC_KEY:
    logger.warning(f"VAPID_PUBLIC_KEY is empty in settings! Checked env_file at: {ENV_PATH}")


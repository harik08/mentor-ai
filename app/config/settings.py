from pathlib import Path
from pydantic_settings import BaseSettings
from typing import Optional
from app.utils.logger import get_logger

logger = get_logger(__name__)

# Resolve .env path relative to the project root (settings.py → config/ → app/ → project_root/)
ENV_PATH = Path(__file__).resolve().parent.parent.parent / ".env"
logger.info(f"Resolved .env path: {ENV_PATH} (exists: {ENV_PATH.exists()})")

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

if not settings.VAPID_PUBLIC_KEY:
    logger.warning(f"VAPID_PUBLIC_KEY is empty! env_file={ENV_PATH}, exists={ENV_PATH.exists()}, cwd={Path.cwd()}")
else:
    logger.info(f"VAPID_PUBLIC_KEY loaded successfully ({len(settings.VAPID_PUBLIC_KEY)} chars)")

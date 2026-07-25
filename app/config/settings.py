import os
from pathlib import Path
from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional
from app.utils.logger import get_logger

logger = get_logger(__name__)

# Resolve .env path relative to the project root (settings.py → config/ → app/ → project_root/)
ENV_PATH = Path(__file__).resolve().parent.parent.parent / ".env"
CWD_ENV = Path.cwd() / ".env"

# Explicitly load .env file into os.environ using python-dotenv
if ENV_PATH.exists():
    load_dotenv(ENV_PATH, override=True)
elif CWD_ENV.exists():
    load_dotenv(CWD_ENV, override=True)

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_PATH) if ENV_PATH.exists() else ".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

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

settings = Settings()

if not settings.VAPID_PUBLIC_KEY:
    logger.warning(f"VAPID_PUBLIC_KEY is empty! env_file={ENV_PATH}, exists={ENV_PATH.exists()}, cwd={Path.cwd()}")
else:
    logger.info(f"VAPID_PUBLIC_KEY loaded successfully ({len(settings.VAPID_PUBLIC_KEY)} chars)")

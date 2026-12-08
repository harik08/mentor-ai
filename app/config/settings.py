import os
from pathlib import Path
from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field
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
    DEEPSEEK_API_KEY: str = ""
    MODEL_PROVIDER: str = "deepseek"
    DEFAULT_MODEL: str = "deepseek/deepseek-chat"
    FALLBACK_MODELS: str = "deepseek/deepseek-chat,gemini/gemini-2.0-flash,gemini/gemini-1.5-flash"
    REASONING_FALLBACK_MODELS: str = "gemini/gemini-2.0-flash,gemini/gemini-1.5-flash,deepseek/deepseek-chat"
    RESPONSE_FALLBACK_MODELS: str = "deepseek/deepseek-chat,gemini/gemini-2.5-flash"
    TEMPERATURE: float = 0.65
    TOP_P: float = 0.9
    MAX_TOKENS: Optional[int] = None  # Reply length is guided by the prompt, not a small cutoff.
    ANALYZER_TEMPERATURE: float = 0.1
    ANALYZER_MAX_TOKENS: int = 1000
    REASONING_EFFORT: str = "low"        # "" disables thinking; low|medium|high
    LLM_TIMEOUT_SECONDS: int = 45
    CHAT_STARTUP_TIMEOUT_SECONDS: float = Field(default=240.0, gt=0)  # room to read and think before replying
    EXTRA_CORS_ORIGINS: str = ""
    OWNER_PASSWORD_HASH: str = ""
    # Off: the app opens without a password. Only safe on this laptop or a private network such as Tailscale.
    LOGIN_REQUIRED: bool = False
    PUBLIC_ORIGIN: str = ""
    SESSION_COOKIE_SECURE: bool = False  # Set true for HTTPS hosting; HTTP is for loopback development.
    ACTIVE_SESSION_SUMMARIZATION_THRESHOLD: int = 30
    MIN_COOLDOWN_MESSAGES: int = 5
    GROQ_API_KEY: str = ""
    GROQ_AUDIO_MODEL: str = "whisper-large-v3-turbo"
    # "cloud": Groq transcribes and Edge TTS speaks (free, nothing runs on this laptop's GPU).
    # "local": Whisper and Kokoro run on this laptop (needs requirements-voice.txt and scripts/setup_voice.py).
    VOICE_ENGINE: str = "cloud"
    VAPID_PUBLIC_KEY: str = ""
    VAPID_PRIVATE_KEY: str = ""
    VAPID_SUBJECT: str = "mailto:example@example.com"

    # Accountability Settings (P5)
    ACC_REPEATED_FAIL_DAYS: int = 3
    ACC_DEADLINE_HORIZON_DAYS: int = 3
    ACC_STALLED_GOAL_DAYS: int = 7
    ACC_STREAK_HIGHLIGHT_MIN: int = 3
    ACC_INACTIVITY_WARN_HOURS: int = 24

    # Daily Check-in & Life Ticker Settings (Workstream E)
    CHECKIN_ENABLED: bool = True
    CHECKIN_HARD_DEADLINE: str = "23:59"
    TICKER_ENABLED: bool = True

    # Token Budgets & Feature Flags (P7 / P8 / P10 knobs)
    HISTORY_TOKEN_BUDGET: int = 6000
    STATE_PACKET_TOKEN_BUDGET: int = 600
    SEMANTIC_MEMORY_TOKEN_BUDGET: int = 800
    SEMANTIC_L2_DISTANCE_MAX: float = 1.18  # Calibrated on a copy; squared L2, not cosine distance.
    ACC_ENABLED: bool = True
    ACC_PROACTIVE_ENABLED: bool = False  # No unsolicited nudges; the mentor talks when you do.
    # Off: replies focus on the person, not tracker/goal status. Set true to bring tracker state back.
    ACC_PACKET_IN_PROMPT: bool = False
    ACC_LEGACY_CONTEXT_FALLBACK: bool = False
    ACC_MAX_PROACTIVE_PER_DAY: int = 1
    ACC_QUIET_HOURS: str = "22:00-08:00"

settings = Settings()

if not settings.VAPID_PUBLIC_KEY:
    logger.warning(f"VAPID_PUBLIC_KEY is empty! env_file={ENV_PATH}, exists={ENV_PATH.exists()}, cwd={Path.cwd()}")
else:
    logger.info(f"VAPID_PUBLIC_KEY loaded successfully ({len(settings.VAPID_PUBLIC_KEY)} chars)")

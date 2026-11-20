import os
from app.services.llm_service import LLMService
from app.config.settings import settings


class GeminiService(LLMService):
    def __init__(self):
        for key in ('GEMINI_API_KEY', 'DEEPSEEK_API_KEY', 'OPENROUTER_API_KEY'):
            value = getattr(settings, key)
            if value:
                os.environ[key] = value
        super().__init__([settings.DEFAULT_MODEL, *[model.strip() for model in settings.FALLBACK_MODELS.split(',') if model.strip()]])

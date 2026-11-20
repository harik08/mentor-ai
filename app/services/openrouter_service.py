import os
from app.services.llm_service import LLMService
from app.config.settings import settings


class OpenRouterService(LLMService):
    def __init__(self, model=None):
        self.model = model or settings.DEFAULT_MODEL
        os.environ['OPENROUTER_API_KEY'] = settings.OPENROUTER_API_KEY
        # Provider namespace routes the same model through the configured provider.
        qualified = self.model if self.model.startswith('openrouter/') else 'openrouter/' + self.model
        super().__init__([qualified])

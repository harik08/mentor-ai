from app.services.llm_service import LLMService
from app.config.settings import settings


class OllamaService(LLMService):
    def __init__(self, model=None):
        self.model = model or settings.DEFAULT_MODEL
        if not self.model.startswith('ollama/'):
            self.model = 'ollama/' + self.model
        super().__init__([self.model])

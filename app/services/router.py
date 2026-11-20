from app.services.llm_service import LLMService
from app.services.openrouter_service import OpenRouterService
from app.services.ollama_service import OllamaService
from app.services.gemini_service import GeminiService
from app.config.settings import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

class LLMRouter:
    """
    Routes requests to the correct LLM provider based on configuration.
    Keeps the routing logic simple for now, making it easy to expand later
    with fallback logic or intelligent routing.
    """
    def __init__(self):
        self.provider = settings.MODEL_PROVIDER.lower()
        self.model = settings.DEFAULT_MODEL
        self.service = self._get_service()

    def _get_service(self) -> LLMService:
        if self.provider == "openrouter":
            return OpenRouterService(self.model)
        elif self.provider == "ollama":
            return OllamaService(self.model)
        elif self.provider in ("gemini", "deepseek"):
            return GeminiService()
        else:
            logger.warning(f"Unknown provider '{self.provider}', falling back to Gemini/LiteLLM.")
            return GeminiService()


    async def get_response(
        self,
        user_message: str,
        system_prompt: str,
        chat_history: list = None,
        override_models: list = None,
        temperature: float = None,
        max_tokens: int = None,
        response_format: dict = None,
        reasoning_effort: str = None
    ) -> str:
        """
        Routes the request to the configured LLM provider and returns the text response.
        """
        try:
            return await self.service.generate_response(
                user_message=user_message,
                system_prompt=system_prompt,
                chat_history=chat_history,
                override_models=override_models,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format=response_format,
                reasoning_effort=reasoning_effort
            )
        except Exception as e:
            logger.error("Model request failed: %s", type(e).__name__)
            raise

    async def get_response_stream(
        self,
        user_message: str,
        system_prompt: str,
        chat_history: list = None,
        override_models: list = None,
        temperature: float = None,
        max_tokens: int = None,
        response_format: dict = None,
        reasoning_effort: str = None
    ):
        """
        Routes the request to the configured LLM provider and yields streaming chunks of text.
        """
        try:
            async for chunk in self.service.generate_response_stream(
                user_message=user_message,
                system_prompt=system_prompt,
                chat_history=chat_history,
                override_models=override_models,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format=response_format,
                reasoning_effort=reasoning_effort
            ):
                yield chunk
        except Exception as e:
            logger.error("Model stream failed: %s", type(e).__name__)
            raise


# Singleton router instance
llm_router = LLMRouter()

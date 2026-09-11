from app.services.llm_service import LLMService
from app.config.settings import settings
from app.utils.logger import get_logger
import litellm
import os

logger = get_logger(__name__)

class OpenRouterService(LLMService):
    def __init__(self, model: str = None):
        self.model = model or settings.DEFAULT_MODEL
        # LiteLLM expects the OpenRouter API key to be in the environment
        os.environ["OPENROUTER_API_KEY"] = settings.OPENROUTER_API_KEY

    async def generate_response(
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
        try:
            logger.info(f"Generating response using OpenRouter model: {self.model}")
            messages = [{"role": "system", "content": system_prompt}]
            
            if chat_history:
                for msg in chat_history:
                    role = "assistant" if msg["role"] == "ai" else msg["role"]
                    messages.append({"role": role, "content": msg["content"]})
                    
            messages.append({"role": "user", "content": user_message})
            kwargs = {
                "temperature": temperature if temperature is not None else getattr(settings, "TEMPERATURE", 0.65),
                "top_p": getattr(settings, "TOP_P", 0.9),
                "max_tokens": max_tokens if max_tokens is not None else getattr(settings, "MAX_TOKENS", 900),
            }
            if response_format is not None:
                kwargs["response_format"] = response_format
            if reasoning_effort is not None:
                kwargs["reasoning_effort"] = reasoning_effort

            response = await litellm.acompletion(
                model=self.model,
                messages=messages,
                **kwargs
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"Error in OpenRouterService: {e}")
            raise RuntimeError(f"Error in OpenRouterService: {e}") from e

    async def generate_response_stream(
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
        try:
            logger.info(f"Streaming response using OpenRouter model: {self.model}")
            messages = [{"role": "system", "content": system_prompt}]
            
            if chat_history:
                for msg in chat_history:
                    role = "assistant" if msg["role"] == "ai" else msg["role"]
                    messages.append({"role": role, "content": msg["content"]})
                    
            messages.append({"role": "user", "content": user_message})
            kwargs = {
                "temperature": temperature if temperature is not None else getattr(settings, "TEMPERATURE", 0.65),
                "top_p": getattr(settings, "TOP_P", 0.9),
                "max_tokens": max_tokens if max_tokens is not None else getattr(settings, "MAX_TOKENS", 900),
                "stream": True
            }
            if response_format is not None:
                kwargs["response_format"] = response_format
            if reasoning_effort is not None:
                kwargs["reasoning_effort"] = reasoning_effort

            response = await litellm.acompletion(
                model=self.model,
                messages=messages,
                **kwargs
            )
            async for chunk in response:
                content = chunk.choices[0].delta.content
                if content:
                    yield content
        except Exception as e:
            logger.error(f"Error in OpenRouterService stream: {e}")
            raise RuntimeError(f"Error in OpenRouterService stream: {e}") from e


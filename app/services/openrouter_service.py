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

    async def generate_response(self, user_message: str, system_prompt: str, chat_history: list = None, override_models: list = None) -> str:
        try:
            logger.info(f"Generating response using OpenRouter model: {self.model}")
            messages = [{"role": "system", "content": system_prompt}]
            
            if chat_history:
                for msg in chat_history:
                    role = "assistant" if msg["role"] == "ai" else msg["role"]
                    messages.append({"role": role, "content": msg["content"]})
                    
            messages.append({"role": "user", "content": user_message})
            response = await litellm.acompletion(
                model=self.model,
                messages=messages,
                temperature=getattr(settings, "TEMPERATURE", 0.9),
                top_p=getattr(settings, "TOP_P", 0.95),
                max_tokens=getattr(settings, "MAX_TOKENS", 1200)
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"Error in OpenRouterService: {e}")
            return "I'm currently experiencing some technical difficulties connecting to my thoughts via OpenRouter. Let's talk again in a moment."

    async def generate_response_stream(self, user_message: str, system_prompt: str, chat_history: list = None, override_models: list = None):
        try:
            logger.info(f"Streaming response using OpenRouter model: {self.model}")
            messages = [{"role": "system", "content": system_prompt}]
            
            if chat_history:
                for msg in chat_history:
                    role = "assistant" if msg["role"] == "ai" else msg["role"]
                    messages.append({"role": role, "content": msg["content"]})
                    
            messages.append({"role": "user", "content": user_message})
            response = await litellm.acompletion(
                model=self.model,
                messages=messages,
                temperature=getattr(settings, "TEMPERATURE", 0.9),
                top_p=getattr(settings, "TOP_P", 0.95),
                max_tokens=getattr(settings, "MAX_TOKENS", 1200),
                stream=True
            )
            async for chunk in response:
                content = chunk.choices[0].delta.content
                if content:
                    yield content
        except Exception as e:
            logger.error(f"Error in OpenRouterService stream: {e}")
            yield "I'm currently experiencing some technical difficulties connecting to my thoughts via OpenRouter. Let's talk again in a moment."


from app.services.llm_service import LLMService
from app.config.settings import settings
from app.utils.logger import get_logger
import litellm
import os

logger = get_logger(__name__)

class GeminiService(LLMService):
    def __init__(self):
        # LiteLLM uses GEMINI_API_KEY and DEEPSEEK_API_KEY for provider authentication
        if settings.GEMINI_API_KEY:
            os.environ["GEMINI_API_KEY"] = settings.GEMINI_API_KEY
        if settings.DEEPSEEK_API_KEY:
            os.environ["DEEPSEEK_API_KEY"] = settings.DEEPSEEK_API_KEY
        if settings.OPENROUTER_API_KEY:
            os.environ["OPENROUTER_API_KEY"] = settings.OPENROUTER_API_KEY
        
        # Parse fallback models
        self.models = [m.strip() for m in settings.FALLBACK_MODELS.split(",") if m.strip()]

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
        last_error = None
        models_to_try = override_models if override_models is not None else self.models
        temp = temperature if temperature is not None else getattr(settings, "TEMPERATURE", 0.65)
        tokens = max_tokens if max_tokens is not None else getattr(settings, "MAX_TOKENS", 900)
        
        timeout = getattr(settings, "LLM_TIMEOUT_SECONDS", 45)
        kwargs = {
            "temperature": temp,
            "top_p": getattr(settings, "TOP_P", 0.9),
            "max_tokens": tokens,
            "timeout": timeout,
        }
        if response_format is not None:
            kwargs["response_format"] = response_format
        if reasoning_effort is not None:
            kwargs["reasoning_effort"] = reasoning_effort

        for model in models_to_try:
            try:
                logger.info(f"Attempting generate_response with Gemini model: {model}")
                messages = [{"role": "system", "content": system_prompt}]
                
                if chat_history:
                    for msg in chat_history:
                        role = "assistant" if msg["role"] == "ai" else msg["role"]
                        messages.append({"role": role, "content": msg["content"]})
                        
                if not (messages and messages[-1].get("role") == "user" and messages[-1].get("content") == user_message):
                    messages.append({"role": "user", "content": user_message})
                response = await litellm.acompletion(
                    model=model,
                    messages=messages,
                    **kwargs
                )
                logger.info(f"Success using model: {model}")
                return response.choices[0].message.content
            except Exception as e:
                logger.warning(f"Model {model} failed: {e}. Trying fallback...")
                last_error = e
                
        logger.error(f"All models failed. Last error: {last_error}")
        raise RuntimeError(f"All models failed in GeminiService. Last error: {last_error}")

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
        last_error = None
        models_to_try = override_models if override_models is not None else self.models
        temp = temperature if temperature is not None else getattr(settings, "TEMPERATURE", 0.65)
        tokens = max_tokens if max_tokens is not None else getattr(settings, "MAX_TOKENS", 900)
        timeout = getattr(settings, "LLM_TIMEOUT_SECONDS", 45)

        kwargs = {
            "temperature": temp,
            "top_p": getattr(settings, "TOP_P", 0.9),
            "max_tokens": tokens,
            "stream": True,
            "timeout": timeout,
        }
        if response_format is not None:
            kwargs["response_format"] = response_format
        if reasoning_effort is not None:
            kwargs["reasoning_effort"] = reasoning_effort

        for model in models_to_try:
            emitted_any = False
            try:
                logger.info(f"Attempting generate_response_stream with Gemini model: {model}")
                messages = [{"role": "system", "content": system_prompt}]
                
                if chat_history:
                    for msg in chat_history:
                        role = "assistant" if msg["role"] == "ai" else msg["role"]
                        messages.append({"role": role, "content": msg["content"]})
                        
                if not (messages and messages[-1].get("role") == "user" and messages[-1].get("content") == user_message):
                    messages.append({"role": "user", "content": user_message})
                response = await litellm.acompletion(
                    model=model,
                    messages=messages,
                    **kwargs
                )
                
                # Yield chunks
                async for chunk in response:
                    content = chunk.choices[0].delta.content
                    if content:
                        emitted_any = True
                        yield content
                
                # Exit the model fallback loop on success
                logger.info(f"Successfully completed stream using model: {model}")
                return
            except Exception as e:
                logger.warning(f"Model {model} failed in stream: {e}. Trying fallback...")
                last_error = e
                if emitted_any:
                    # Do not fall back to next model after partial output has already been streamed
                    raise
                
        logger.error(f"All models failed in stream. Last error: {last_error}")
        raise RuntimeError(f"All models failed in GeminiService stream. Last error: {last_error}")


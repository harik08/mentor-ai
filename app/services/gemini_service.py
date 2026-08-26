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

    async def generate_response(self, user_message: str, system_prompt: str, chat_history: list = None, override_models: list = None) -> str:
        last_error = None
        models_to_try = override_models if override_models is not None else self.models
        for model in models_to_try:
            try:
                logger.info(f"Attempting generate_response with Gemini model: {model}")
                messages = [{"role": "system", "content": system_prompt}]
                
                if chat_history:
                    for msg in chat_history:
                        role = "assistant" if msg["role"] == "ai" else msg["role"]
                        messages.append({"role": role, "content": msg["content"]})
                        
                messages.append({"role": "user", "content": user_message})
                response = await litellm.acompletion(
                    model=model,
                    messages=messages,
                    temperature=settings.TEMPERATURE,
                    top_p=settings.TOP_P,
                    max_tokens=None
                )
                logger.info(f"Success using model: {model}")
                return response.choices[0].message.content
            except Exception as e:
                logger.warning(f"Model {model} failed: {e}. Trying fallback...")
                last_error = e
                
        logger.error(f"All models failed. Last error: {last_error}")
        return "I'm currently experiencing some technical difficulties connecting to all of my Gemini fallback thoughts. Let's talk again in a moment."

    async def generate_response_stream(self, user_message: str, system_prompt: str, chat_history: list = None, override_models: list = None):
        last_error = None
        models_to_try = override_models if override_models is not None else self.models
        for model in models_to_try:
            emitted_any = False
            try:
                logger.info(f"Attempting generate_response_stream with Gemini model: {model}")
                messages = [{"role": "system", "content": system_prompt}]
                
                if chat_history:
                    for msg in chat_history:
                        role = "assistant" if msg["role"] == "ai" else msg["role"]
                        messages.append({"role": role, "content": msg["content"]})
                        
                messages.append({"role": "user", "content": user_message})
                response = await litellm.acompletion(
                    model=model,
                    messages=messages,
                    temperature=settings.TEMPERATURE,
                    top_p=settings.TOP_P,
                    max_tokens=None,
                    stream=True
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
        yield "I'm currently experiencing technical difficulties connecting to my Gemini thoughts. Let's talk again in a moment."


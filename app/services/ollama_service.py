from app.services.llm_service import LLMService
from app.config.settings import settings
from app.utils.logger import get_logger
import litellm

logger = get_logger(__name__)

class OllamaService(LLMService):
    def __init__(self, model: str = None):
        self.model = model or settings.DEFAULT_MODEL
        # LiteLLM needs the ollama/ prefix to route to the Ollama provider
        if not self.model.startswith("ollama/"):
            self.model = f"ollama/{self.model}"

    async def generate_response(self, user_message: str, system_prompt: str, chat_history: list = None, override_models: list = None) -> str:
        try:
            logger.info(f"Generating response using Ollama model: {self.model}")
            messages = [{"role": "system", "content": system_prompt}]
            
            if chat_history:
                # Add previous messages for conversational flow
                # Litellm accepts standard {"role": "user/assistant", "content": "..."} format
                for msg in chat_history:
                    # Map roles appropriately (db might store "ai" but litellm expects "assistant")
                    role = "assistant" if msg["role"] == "ai" else msg["role"]
                    messages.append({"role": role, "content": msg["content"]})
                    
            messages.append({"role": "user", "content": user_message})
            # Default Ollama local endpoint
            response = await litellm.acompletion(
                model=self.model,
                messages=messages,
                api_base="http://localhost:11434"
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"Error in OllamaService: {e}")
            return "I'm currently experiencing technical difficulties connecting to my local thoughts. Ensure Ollama is running."

    async def generate_response_stream(self, user_message: str, system_prompt: str, chat_history: list = None, override_models: list = None):
        try:
            logger.info(f"Streaming response using Ollama model: {self.model}")
            messages = [{"role": "system", "content": system_prompt}]
            
            if chat_history:
                for msg in chat_history:
                    role = "assistant" if msg["role"] == "ai" else msg["role"]
                    messages.append({"role": role, "content": msg["content"]})
                    
            messages.append({"role": "user", "content": user_message})
            response = await litellm.acompletion(
                model=self.model,
                messages=messages,
                api_base="http://localhost:11434",
                stream=True
            )
            async for chunk in response:
                content = chunk.choices[0].delta.content
                if content:
                    yield content
        except Exception as e:
            logger.error(f"Error in OllamaService stream: {e}")
            yield "I'm currently experiencing technical difficulties connecting to my local thoughts. Ensure Ollama is running."


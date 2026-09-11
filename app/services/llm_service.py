from abc import ABC, abstractmethod
from typing import List, Dict

class LLMService(ABC):
    """Base interface for all LLM providers."""
    
    @abstractmethod
    async def generate_response(
        self,
        user_message: str,
        system_prompt: str,
        chat_history: List[Dict] = None,
        override_models: List[str] = None,
        temperature: float = None,
        max_tokens: int = None,
        response_format: dict = None,
        reasoning_effort: str = None
    ) -> str:
        """Generates a response from the underlying LLM."""
        pass

    @abstractmethod
    async def generate_response_stream(
        self,
        user_message: str,
        system_prompt: str,
        chat_history: List[Dict] = None,
        override_models: List[str] = None,
        temperature: float = None,
        max_tokens: int = None,
        response_format: dict = None,
        reasoning_effort: str = None
    ):
        """Generates a streaming response from the underlying LLM."""
        pass


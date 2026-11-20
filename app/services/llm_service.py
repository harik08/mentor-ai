"""The existing providers share LiteLLM's message, timeout and fallback contract."""
import asyncio
import litellm
from app.config.settings import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)


class LLMService:
    def __init__(self, models):
        self.models = list(dict.fromkeys(models))

    def request_args(self, user_message, system_prompt, chat_history, temperature, max_tokens, response_format, reasoning_effort):
        messages = [{'role': 'system', 'content': system_prompt}]
        for message in chat_history or []:
            role = 'assistant' if message.get('role') == 'ai' else message.get('role')
            if role not in ('user', 'assistant') or not isinstance(message.get('content'), str):
                raise ValueError('Chat history accepts only user and assistant text')
            messages.append({'role': role, 'content': message['content']})
        if messages[-1] != {'role': 'user', 'content': user_message}:
            messages.append({'role': 'user', 'content': user_message})
        kwargs = {'messages': messages, 'temperature': settings.TEMPERATURE if temperature is None else temperature,
                  'top_p': settings.TOP_P, 'timeout': settings.LLM_TIMEOUT_SECONDS}
        tokens = settings.MAX_TOKENS if max_tokens is None else max_tokens
        if tokens is not None:
            kwargs['max_tokens'] = tokens
        if response_format is not None:
            kwargs['response_format'] = response_format
        if reasoning_effort is not None:
            kwargs['reasoning_effort'] = reasoning_effort
        return kwargs

    async def generate_response(self, user_message, system_prompt, chat_history=None, override_models=None,
                                temperature=None, max_tokens=None, response_format=None, reasoning_effort=None):
        args = self.request_args(user_message, system_prompt, chat_history, temperature, max_tokens, response_format, reasoning_effort)
        for model in dict.fromkeys(self.models if override_models is None else override_models):
            try:
                response = await asyncio.wait_for(litellm.acompletion(model=model, **self.model_args(model), **self.fit_context(self.for_model(args, model), model)), settings.LLM_TIMEOUT_SECONDS)
                choice = response.choices[0]
                content = choice.message.content
                self.log_completion(model, choice, getattr(response, 'usage', None))
                if getattr(choice, 'finish_reason', None) in ('length', 'content_filter'):
                    raise RuntimeError('The provider did not finish the reply')
                if not isinstance(content, str) or not content.strip():
                    raise RuntimeError('The provider returned no answer text')
                return content
            except Exception as error:
                logger.warning('Model %s failed: %s', model, type(error).__name__)
        raise RuntimeError('The configured models could not provide a complete reply. Check provider access and model availability.')

    async def generate_response_stream(self, user_message, system_prompt, chat_history=None, override_models=None,
                                       temperature=None, max_tokens=None, response_format=None, reasoning_effort=None):
        args = self.request_args(user_message, system_prompt, chat_history, temperature, max_tokens, response_format, reasoning_effort)
        for model in dict.fromkeys(self.models if override_models is None else override_models):
            emitted = False
            finished = False
            response = None
            try:
                response = await asyncio.wait_for(litellm.acompletion(model=model, stream=True, **self.model_args(model), **self.fit_context(self.for_model(args, model), model)), settings.LLM_TIMEOUT_SECONDS)
                async for chunk in response:
                    if not chunk.choices:
                        continue  # Some providers send usage separately from answer choices.
                    choice = chunk.choices[0]
                    content = choice.delta.content
                    if content:
                        emitted = True
                        yield content
                    if getattr(choice, 'finish_reason', None):
                        self.log_completion(model, choice, getattr(chunk, 'usage', None))
                        if choice.finish_reason != 'stop':
                            raise RuntimeError('The provider did not finish the reply')
                        finished = True
                if not emitted:
                    raise RuntimeError('The provider returned no answer text')
                if not finished:
                    raise RuntimeError('The provider stream ended without confirming completion')
                return
            except Exception as error:
                cause = getattr(error, 'original_exception', None)
                logger.warning('Model %s stream failed: %s cause=%s status=%s', model, type(error).__name__,
                               type(cause).__name__ if cause else '', getattr(cause or error, 'status_code', None))
                if emitted:
                    raise RuntimeError('The reply was interrupted; it cannot continue with another model.') from None
            finally:
                close = getattr(response, 'aclose', None)
                if close:
                    try:
                        await close()
                    except Exception as error:
                        logger.warning('Provider stream cleanup failed: %s', type(error).__name__)
        raise RuntimeError('The configured models could not start a reply. Check provider access and model availability.')

    @staticmethod
    def fit_context(args, model):
        """Use installed provider metadata; discard older turns, never clip the latest request."""
        from app.utils.tokens import count_tokens
        info = litellm.model_cost.get(model, {})
        capacity = info.get('max_input_tokens')
        if not isinstance(capacity, int) or capacity <= 0:
            return args  # Unknown model metadata is not permission to invent a restrictive limit.
        reserve = args.get('max_tokens') or min(info.get('max_output_tokens') or 8192, 8192)
        available = max(0, capacity - reserve - 256)
        messages = list(args['messages'])
        while sum(count_tokens(m['content'], model=model) + 8 for m in messages) > available:
            if len(messages) <= 2:
                raise ValueError('The current request and instructions exceed this model’s context capacity.')
            del messages[1]
            while len(messages) > 2 and messages[1]['role'] == 'assistant':
                del messages[1]
        return {**args, 'messages': messages}

    @staticmethod
    def for_model(args, model):
        """Drop thinking settings for models that do not support them instead of failing."""
        if 'reasoning_effort' not in args:
            return args
        try:
            supported = litellm.supports_reasoning(model=model)
        except Exception:
            supported = False
        return args if supported else {k: v for k, v in args.items() if k != 'reasoning_effort'}

    @staticmethod
    def model_args(model):
        return {'api_base': 'http://localhost:11434'} if model.startswith('ollama/') else {}

    @staticmethod
    def log_completion(model, choice, usage):
        logger.info('Model=%s finish_reason=%s input_tokens=%s output_tokens=%s', model,
                    getattr(choice, 'finish_reason', None), getattr(usage, 'prompt_tokens', None), getattr(usage, 'completion_tokens', None))

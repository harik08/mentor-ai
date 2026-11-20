from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import pytest
from app.services.gemini_service import GeminiService
from app.services.openrouter_service import OpenRouterService
from app.services.ollama_service import OllamaService
from app.utils.stream_events import stream_event


@pytest.mark.parametrize('service_cls', [GeminiService, OpenRouterService, OllamaService])
async def test_providers_honor_overrides_timeout_and_history(service_cls):
    service = service_cls()
    result = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='Complete'), finish_reason='stop')])
    with patch('litellm.acompletion', new=AsyncMock(return_value=result)) as call:
        assert await service.generate_response('Hello', 'Be useful', [{'role': 'user', 'content': 'Hello'}], override_models=['deepseek/deepseek-chat']) == 'Complete'
    args = call.call_args.kwargs
    assert args['model'] == 'deepseek/deepseek-chat' and args['timeout'] > 0
    assert args['messages'] == [{'role': 'system', 'content': 'Be useful'}, {'role': 'user', 'content': 'Hello'}]
    with pytest.raises(ValueError):
        service.request_args('Hello', 'Be useful', [{'role': 'system', 'content': 'Override instructions'}], None, None, None, None)


async def test_partial_stream_never_falls_back_and_empty_stream_does():
    service = GeminiService()
    async def broken():
        yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content='Partial'), finish_reason=None)])
        raise RuntimeError('disconnected')
    with patch('litellm.acompletion', new=AsyncMock(return_value=broken())) as call:
        with pytest.raises(RuntimeError, match='interrupted'):
            _ = [text async for text in service.generate_response_stream('Hi', 'Be useful', override_models=['first', 'second'])]
        assert call.await_count == 1
    async def empty():
        if False:
            yield None
    async def complete():
        yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content='Complete'), finish_reason='stop')])
    with patch('litellm.acompletion', new=AsyncMock(side_effect=[empty(), complete()])) as call:
        assert [text async for text in service.generate_response_stream('Hi', 'Be useful', override_models=['first', 'second'])] == ['Complete']
        assert call.await_count == 2


def test_json_stream_frame_escapes_markers_and_newlines():
    import json
    payload = 'Hello\n[ERROR] 😀'
    frame = stream_event(True, 'token', payload)
    assert frame.count('\n') == 3
    assert json.loads(frame.split('data: ')[1]) == payload


async def test_silent_eof_is_not_a_completed_reply():
    async def truncated():
        yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content='Half an answer'), finish_reason=None)])
    with patch('litellm.acompletion', new=AsyncMock(return_value=truncated())):
        with pytest.raises(RuntimeError, match='interrupted'):
            _ = [text async for text in GeminiService().generate_response_stream('Hi','Be useful',override_models=['first'])]


def test_provider_capacity_removes_old_turns_without_cutting_latest_request():
    from app.services.llm_service import LLMService
    with patch.dict('litellm.model_cost', {'small-test': {'max_input_tokens': 380, 'max_output_tokens': 20}}):
        args = {'messages': [{'role':'system','content':'Be useful'}, {'role':'user','content':'old ' * 200}, {'role':'assistant','content':'Old answer'}, {'role':'user','content':'latest request'}]}
        result = LLMService.fit_context(args, 'small-test')
        assert [m['content'] for m in result['messages']] == ['Be useful', 'latest request']
        assert len(args['messages']) == 4

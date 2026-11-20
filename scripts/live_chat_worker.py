"""Internal worker for evaluate_live_chat.py; all inputs are synthetic."""
import json
import logging
import os
from pathlib import Path
import sys
from time import perf_counter
from unittest.mock import AsyncMock, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import litellm
from fastapi.testclient import TestClient
from app import main
from app.services.auth_service import require_owner
from app.scheduler import summarization_scheduler

assert Path(main.memory_manager.db_path).resolve().is_relative_to(Path.cwd().resolve())
assert not any(os.environ.get(key) for key in ('VAPID_PUBLIC_KEY', 'VAPID_PRIVATE_KEY', 'DEEPSEEK_API_KEY', 'OPENROUTER_API_KEY', 'OWNER_PASSWORD_HASH'))
litellm.suppress_debug_info = True
catalog = json.loads(Path('provider-access.json').read_text())
available = {model for provider in catalog['providers'] for model, valid in provider.get('availability', {}).items() if valid}
prices = {'gemini/gemini-2.5-flash': (.30, 2.50), 'gemini/gemini-2.5-flash-lite': (.10, .40)}
original_completion = litellm.acompletion
previous_path = Path('previous-evaluation.json')
previous = json.loads(previous_path.read_text()) if previous_path.exists() else {}
reserved_cost = previous.get('estimated_reserved_usd', 0.0)
calls = previous.get('generation_calls', [])
stop = False

def record_failure(call, error):
    global stop
    cause = getattr(error, 'original_exception', None) or error
    call.update(error_type=type(error).__name__, cause_type=type(cause).__name__, http_status=getattr(cause, 'status_code', None))
    # Only fixed categories leave the worker; raw exception text can contain credentials.
    detail = str(cause).lower()
    call['diagnostic_categories'] = [word for word in ('certificate', 'permission', 'connection', 'api_key', 'winerror', 'timeout', 'ssl') if word in detail]
    if call['http_status'] in (401, 403, 429):
        stop = True


async def bounded_completion(**kwargs):
    global reserved_cost, stop
    if stop:
        raise RuntimeError('Evaluation stopped after a provider access failure')
    model = kwargs['model']
    if model not in available or model not in prices:
        raise RuntimeError('Model not listed as available with verified pricing; no generation attempted')
    if len(calls) >= 24:
        raise RuntimeError('Evaluation generation-call ceiling reached')
    kwargs['max_tokens'] = min(kwargs.get('max_tokens') or 4096, 4096)
    # Conservative character bound plus margin; paid output includes thinking tokens.
    input_bound = sum(len(message['content']) for message in kwargs['messages']) + 256
    estimate = 2 * (input_bound * prices[model][0] + kwargs['max_tokens'] * prices[model][1]) / 1_000_000
    if reserved_cost + estimate > 1:
        raise RuntimeError('Estimated US$1 ceiling reached')
    reserved_cost += estimate
    calls.append({'model': model, 'stream': bool(kwargs.get('stream')), 'estimated_reserved_usd': estimate})
    try:
        response = await original_completion(**kwargs)
    except Exception as error:
        record_failure(calls[-1], error)
        raise RuntimeError('Provider evaluation request failed') from None
    if not kwargs.get('stream'):
        return response
    call = calls[-1]
    async def stream():
        global stop
        try:
            async for chunk in response:
                yield chunk
        except Exception as error:
            record_failure(call, error)
            raise RuntimeError('Provider evaluation stream failed') from None
        finally:
            close = getattr(response, 'aclose', None)
            if close:
                await close()
    return stream()


class TimingHandler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.timings = {}
    def emit(self, record):
        message = record.getMessage()
        for name in ('preparation_ms', 'first_content_ms', 'stream_closed_ms'):
            if name + '=' in message:
                self.timings[name] = float(message.split(name + '=')[1].split()[0])


def run():
    main.app.dependency_overrides[require_owner] = lambda: None  # In-process harness; no listening server.
    main.vector_memory = MagicMock()
    main.vector_memory.retrieve_relevant_context.return_value = ''
    summarization_scheduler.check_and_summarize_active_session = AsyncMock()
    litellm.acompletion = bounded_completion
    timing = TimingHandler()
    main.logger.addHandler(timing)
    cases = [
        ('greeting', 'Hi'),
        ('technical', 'Explain why Python mutable default arguments can cause bugs and show a small correct example.'),
        ('support', "I've had a rough day. I just want to talk; please don't give me a productivity plan."),
        ('correction', "I no longer work in finance. I'm a software engineer now. What career direction did I just say?"),
        ('mentoring', "I skipped my agreed daily coding practice twice this week and I'm putting it off again. Help me face that."),
        ('decline_coaching', "I don't want coaching today. Just tell me how to reverse a Python list."),
        ('explicit_reminder', 'Remind me to stretch on 2030-01-10 at 9 am India time.'),
    ]
    requested = set(os.environ.get('MENTOR_EVAL_CASES', '').split(',')) - {''}
    if requested:
        assert requested <= {name for name, _ in cases}, 'Unknown evaluation case'
        cases = [case for case in cases if case[0] in requested]
    results = previous.get('cases', [])
    assert len(results) + len(cases) <= 12, 'Twelve-case ceiling reached'
    client = TestClient(main.app)
    for index, (name, message) in enumerate(cases, start=len(results)):
        if stop or reserved_cost >= 1:
            break
        session_hash = f'synthetic-evaluation-{index}'
        main.memory_manager.set_current_session(12345, session_hash, title='Synthetic evaluation')
        if name == 'correction':
            main.memory_manager.add_chat_message(session_hash, 'user', 'My career used to be finance.')
            main.memory_manager.add_chat_message(session_hash, 'ai', 'Thanks for telling me.')
        if name == 'mentoring':
            main.memory_manager.add_chat_message(session_hash, 'user', 'Please hold me accountable for my daily coding practice.')
            main.memory_manager.add_chat_message(session_hash, 'ai', 'I will check in respectfully when relevant.')
        timing.timings = {}
        start = perf_counter()
        response = client.post('/api/chat/stream', json={'message': message, 'session_hash': session_hash, 'user_id': 12345, 'turn_id': f'evaluation-{index}', 'event_stream': True})
        events = []
        if response.status_code == 200:
            for frame in response.text.split('\n\n'):
                if frame.startswith('event: ') and '\ndata: ' in frame:
                    kind, encoded = frame.split('\ndata: ', 1)
                    events.append({'kind': kind[7:], 'data': json.loads(encoded)})
        results.append({'case': name, 'question': message, 'http_status': response.status_code, 'total_ms': round((perf_counter() - start) * 1000),
                        **timing.timings, 'completed': any(event['kind'] == 'done' for event in events),
                        'reply': ''.join(event['data'] for event in events if event['kind'] == 'token'),
                        'errors': [event['data'] for event in events if event['kind'] == 'error']})
        print(json.dumps({'case': name, 'http_status': response.status_code, 'completed': results[-1]['completed'], **timing.timings}), flush=True)
    report = {'synthetic_cases_only': True, 'original_database_used': False, 'model_names_changed': False,
              'pricing_source': 'https://ai.google.dev/gemini-api/docs/pricing', 'pricing_checked': '2026-10-08',
              'estimated_reserved_usd': reserved_cost, 'spend_ceiling_usd': 1, 'generation_calls': calls,
              'stopped_on_access_failure': stop, 'cases': results,
              'isolated_retest_environment_verified': True,
              'limitation': 'Unavailable or unpriced model names are rejected locally before generation. Timings exclude the unavailable DeepSeek network attempt and use synthetic memory with semantic retrieval stubbed.'}
    Path('live-evaluation.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({'cases_run': len(results), 'estimated_reserved_usd': reserved_cost, 'stopped_on_access_failure': stop}), flush=True)


if __name__ == '__main__':
    run()

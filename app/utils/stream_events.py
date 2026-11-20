"""JSON framing keeps protocol events separate from model answer text."""
import json


def stream_event(enabled, kind, data=""):
    if enabled:
        return f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
    labels = {'thought': 'THOUGHT', 'task': 'TASK_PROPOSAL', 'action': 'ACTION_BRIDGE',
              'plan': 'RESEARCH_PLAN', 'error': 'ERROR'}
    if kind == 'token':
        return data
    if kind == 'ready':
        return '[CONTENT] '
    if kind == 'done':
        return '\n[STREAM_END]\n'
    value = json.dumps(data) if isinstance(data, dict) else data
    return ('\n' if kind == 'error' else '') + f'[{labels[kind]}] {value}\n'

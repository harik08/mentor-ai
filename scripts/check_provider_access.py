"""Read-only model availability probe. No generation, conversation data, or model changes."""
import json
from pathlib import Path
import sys
import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


def main():
    env = dotenv_values(ROOT / '.env')
    configured = set()
    for key in ('DEFAULT_MODEL', 'FALLBACK_MODELS', 'REASONING_FALLBACK_MODELS', 'RESPONSE_FALLBACK_MODELS'):
        configured.update(model.strip() for model in (env.get(key) or '').split(',') if model.strip())
    if not configured:
        print('No configured models found; nothing sent.')
        return 1
    report = {'generation_calls': 0, 'conversation_data_sent': False, 'providers': []}
    probes = [
        ('deepseek', 'https://api.deepseek.com/models', 'DEEPSEEK_API_KEY', 'Authorization'),
        ('gemini', 'https://generativelanguage.googleapis.com/v1beta/models', 'GEMINI_API_KEY', 'x-goog-api-key'),
    ]
    for provider, url, key_name, header in probes:
        models = sorted(model for model in configured if model.startswith(provider + '/'))
        if not models:
            continue
        key = env.get(key_name)
        if not key:
            report['providers'].append({'provider': provider, 'status': 'key_missing', 'models': models})
            break
        value = 'Bearer ' + key if header == 'Authorization' else key
        try:
            response = httpx.get(url, headers={header: value}, timeout=15)
            entry = {'provider': provider, 'http_status': response.status_code, 'models': models}
            if response.status_code == 200:
                payload = response.json()
                available = {item.get('id', item.get('name', '')).removeprefix('models/') for item in payload.get('data', payload.get('models', []))}
                entry['availability'] = {model: model.split('/', 1)[1] in available for model in models}
            else:
                entry['status'] = 'access_failed'
            report['providers'].append(entry)
            if response.status_code != 200:
                break  # The owner asked to stop if existing keys fail.
        except Exception as error:
            report['providers'].append({'provider': provider, 'status': 'network_or_access_failed', 'error_type': type(error).__name__})
            break
    destination = ROOT / '.checks' / 'provider-access.json'
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report))
    return 0


if __name__ == '__main__':
    sys.exit(main())

"""Bounded anonymized evaluation in a disposable app, never against the backup.

Seven end-to-end cases; at most US$1 estimated reserved generation cost.
Requires explicit key-reuse authorization. Run only for the agreed evaluation.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import argparse
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--cases', help='Comma-separated synthetic cases to retest; total ceiling stays 12.')
    args = parser.parse_args()
    settings = dotenv_values(ROOT / '.env')
    previous_path = ROOT / '.checks/live-evaluation.json'
    previous = json.loads(previous_path.read_text()) if previous_path.exists() else None
    if previous and not args.cases:
        raise SystemExit('An evaluation already exists. Select specific retests with --cases.')
    if previous and previous.get('stopped_on_access_failure'):
        raise SystemExit('The authorized evaluation stopped after a provider access failure.')
    # LiteLLM discovers ancestor .env files; keep the sandbox outside this backup.
    with tempfile.TemporaryDirectory(prefix='mentor-live-eval-') as directory:
        sandbox = Path(directory)
        shutil.copytree(ROOT / 'app', sandbox / 'app', ignore=shutil.ignore_patterns('db', 'models', '__pycache__', '*.log'))
        (sandbox / 'app/__init__.py').touch()
        shutil.copy2(ROOT / 'scripts/live_chat_worker.py', sandbox / 'worker.py')
        shutil.copy2(ROOT / '.checks/provider-access.json', sandbox / 'provider-access.json')
        if previous:
            (sandbox / 'previous-evaluation.json').write_text(json.dumps(previous), encoding='utf-8')
        env = os.environ.copy()
        for key in ('MODEL_PROVIDER', 'DEFAULT_MODEL', 'FALLBACK_MODELS', 'REASONING_FALLBACK_MODELS', 'RESPONSE_FALLBACK_MODELS', 'GEMINI_API_KEY'):
            if settings.get(key):
                env[key] = settings[key]
        for key in ('DEEPSEEK_API_KEY', 'OPENROUTER_API_KEY', 'OPENAI_API_KEY', 'GROQ_API_KEY', 'OWNER_PASSWORD_HASH', 'VAPID_PUBLIC_KEY', 'VAPID_PRIVATE_KEY', 'PYTHONPATH'):
            env.pop(key, None)
        env['LITELLM_LOCAL_MODEL_COST_MAP'] = 'True'
        env['PYTHON_DOTENV_DISABLED'] = '1'
        if args.cases:
            env['MENTOR_EVAL_CASES'] = args.cases
        result = subprocess.run([sys.executable, '-I', str(sandbox / 'worker.py')], cwd=sandbox, env=env)
        report = sandbox / 'live-evaluation.json'
        if report.exists():
            shutil.copy2(report, ROOT / '.checks/live-evaluation.json')
        return result.returncode


if __name__ == '__main__':
    sys.exit(main())

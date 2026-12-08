"""Keep model and library files local: nothing is fetched from the internet when the backend starts.

Imported first by app/main.py, before any library reads these settings.
- LiteLLM uses the price list bundled with it instead of downloading it from GitHub on every start.
- Hugging Face (the embedding model) only reads app/models; it never checks the Hub for updates.
To fetch a model on purpose, use the setup scripts (for example scripts/setup_voice.py); they do not import this.
"""
import os

from app.config.paths import PROJECT_ROOT

_DEFAULTS = {
    "LITELLM_LOCAL_MODEL_COST_MAP": "True",
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "HF_HUB_DISABLE_TELEMETRY": "1",
    "HF_HOME": str(PROJECT_ROOT / "app" / "models" / "hf-cache"),
}

for _key, _value in _DEFAULTS.items():
    os.environ.setdefault(_key, _value)

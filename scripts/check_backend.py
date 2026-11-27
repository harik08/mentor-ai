"""Run backend tests in a disposable project, never against the owner's backup.

Usage: python scripts/check_backend.py -q
Requires the existing backend and test dependencies (optional ML packages are stubbed).
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def main():
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="mentor-ai-tests-") as directory:
        sandbox = Path(directory)
        for folder in ("app", "tests", "scripts"):
            shutil.copytree(root / folder, sandbox / folder,
                            ignore=shutil.ignore_patterns("db", "__pycache__", "*.log"))
        # A regular package prevents imports from falling through to another checkout.
        (sandbox / "app" / "__init__.py").touch()
        shutil.copy2(root / "pytest.ini", sandbox / "pytest.ini")
        (sandbox / "docs").mkdir()
        shutil.copy2(root / "docs" / "token_baseline.json", sandbox / "docs" / "token_baseline.json")
        env = os.environ.copy()
        env["LITELLM_MODE"] = "PRODUCTION"  # stop litellm loading the owner's real .env
        for key in ("OPENROUTER_API_KEY", "GEMINI_API_KEY", "DEEPSEEK_API_KEY", "GROQ_API_KEY",
                    "VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY", "OWNER_PASSWORD_HASH", "PYTHONPATH"):
            env.pop(key, None)
        return subprocess.run([sys.executable, "-I", "-m", "pytest", "--basetemp", str(sandbox / 'pytest-temp'), *sys.argv[1:]],
                              cwd=sandbox, env=env).returncode


if __name__ == "__main__":
    raise SystemExit(main())

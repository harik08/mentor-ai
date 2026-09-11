"""
app/config/paths.py — Centralized absolute paths to eliminate CWD dependency.
"""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DB_DIR = PROJECT_ROOT / "app" / "db"
DB_PATH = str(DB_DIR / "memories.db")
DB_DIR.mkdir(parents=True, exist_ok=True)

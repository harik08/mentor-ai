"""
conftest.py — Shared pytest fixtures for the Mentor AI backend tests.

Adds the project root to sys.path so imports like `from app.xxx import ...`
work correctly regardless of where pytest is invoked from on the Linux VPS.
"""
import sys
import os
import types
from datetime import datetime
from unittest.mock import MagicMock, AsyncMock
import pytest

# Ensure the project root is always on the Python path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# Stub optional heavy ML / vector dependencies if not installed in current test env
if "chromadb" not in sys.modules:
    try:
        import chromadb  # noqa: F401
    except ImportError:
        chroma_stub = types.ModuleType("chromadb")
        chroma_stub.PersistentClient = MagicMock()
        sys.modules["chromadb"] = chroma_stub

if "langchain_chroma" not in sys.modules:
    try:
        import langchain_chroma  # noqa: F401
    except ImportError:
        lc_chroma_stub = types.ModuleType("langchain_chroma")
        lc_chroma_stub.Chroma = MagicMock()
        sys.modules["langchain_chroma"] = lc_chroma_stub

if "langchain_community" not in sys.modules:
    try:
        import langchain_community  # noqa: F401
    except ImportError:
        lc_comm_stub = types.ModuleType("langchain_community")
        lc_emb_stub = types.ModuleType("langchain_community.embeddings")
        lc_emb_stub.HuggingFaceEmbeddings = MagicMock()
        sys.modules["langchain_community"] = lc_comm_stub
        sys.modules["langchain_community.embeddings"] = lc_emb_stub

if "litellm" not in sys.modules:
    try:
        import litellm  # noqa: F401
    except ImportError:
        litellm_stub = types.ModuleType("litellm")
        litellm_stub.token_counter = MagicMock(side_effect=lambda model=None, text="", messages=None: len(text) // 4)
        sys.modules["litellm"] = litellm_stub

from app.memory.memory_manager import MemoryManager


@pytest.fixture
def temp_db(tmp_path):
    """
    Creates an isolated temporary SQLite database for testing.
    Initializes a fresh schema and yields the MemoryManager instance.
    """
    db_file = tmp_path / "test.db"
    mm = MemoryManager(db_path=str(db_file))
    yield mm


@pytest.fixture
def frozen_now():
    """
    Returns a fixed IST datetime for predictable date/time testing:
    2026-08-25 09:00:00.
    """
    return datetime(2026, 8, 25, 9, 0)


@pytest.fixture
def frozen_today():
    """
    Returns a fixed date for predictable date testing: 2026-08-25.
    """
    return datetime(2026, 8, 25).date()


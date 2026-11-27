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

# litellm loads the nearest .env on import; with the venv inside the project that is the
# owner's real .env (API keys, feature switches). Tests must never see it.
os.environ["LITELLM_MODE"] = "PRODUCTION"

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
        litellm_stub.acompletion = AsyncMock()
        litellm_stub.token_counter = MagicMock(side_effect=lambda model=None, text="", messages=None: len(text) // 4)
        sys.modules["litellm"] = litellm_stub

from app.memory.memory_manager import MemoryManager


@pytest.fixture(autouse=True)
def isolate_legacy_api_tests(request):
    """Feature tests use a dependency override; login tests exercise the real boundary."""
    if request.node.get_closest_marker('auth'):
        yield
        return
    from app.main import app
    from app.services.auth_service import require_owner
    app.dependency_overrides[require_owner] = lambda: None
    yield
    app.dependency_overrides.pop(require_owner, None)


@pytest.fixture(autouse=True)
def block_unmocked_model_calls(monkeypatch):
    """Unit tests must never reach a paid model, even after module replacement."""
    blocked = AsyncMock(side_effect=AssertionError("Mock the model call at its use site"))
    monkeypatch.setattr("litellm.acompletion", blocked)
    yield
    assert blocked.await_count == 0, "An unmocked model call escaped the test's mock"


@pytest.fixture(autouse=True)
def no_background_suggestions(monkeypatch):
    """Chat tests do not mock the suggestion detector's model call; tests of it start it themselves."""
    monkeypatch.setattr("app.memory.suggestions.start_for_turn", lambda *args, **kwargs: None)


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


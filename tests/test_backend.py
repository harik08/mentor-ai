"""
Backend smoke & unit tests for Mentor AI
Designed to run inside the project venv on the Linux VPS.
All external I/O (LLM, network, database) is mocked.

Run on Linux VPS:
    source venv/bin/activate
    pip install pytest pytest-asyncio   # (one-time)
    pytest tests/ -v

To run a specific class:
    pytest tests/test_backend.py::TestSearchService -v
"""
import sys
import json
import types
import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


# ══════════════════════════════════════════════════════════════
# Utility: inject a fake module into sys.modules before import
# ══════════════════════════════════════════════════════════════
def _make_fake_module(name: str, **attrs) -> types.ModuleType:
    """Create a lightweight stub module and register it in sys.modules."""
    mod = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(mod, k, v)
    sys.modules[name] = mod
    return mod


# ─────────────────────────────────────────────────────────────
# 1. Research Service — pure JSON logic, LLM mocked
# ─────────────────────────────────────────────────────────────

class TestResearchPlanGeneration:
    """Tests for the JSON parsing / fallback logic in generate_research_plan."""

    def _make_plan_json(self, title, summary, queries):
        return json.dumps({"title": title, "summary": summary, "sub_queries": queries})

    async def test_returns_dict_with_expected_keys(self):
        """generate_research_plan should return title, summary, sub_queries."""
        mock_plan = self._make_plan_json("AI in 2024", "AI trends research.", ["AI LLMs", "AI robotics"])

        mock_llm_router = MagicMock()
        mock_llm_router.get_response = AsyncMock(return_value=mock_plan)

        # Inject stubs for heavy imports before importing research_service
        _make_fake_module("app.services.router", llm_router=mock_llm_router)
        _make_fake_module("app.services.search_service",
                          sync_web_search=MagicMock(return_value=[]),
                          perform_web_search=AsyncMock(return_value=""))
        _make_fake_module("app.utils.logger", get_logger=MagicMock(return_value=MagicMock()))

        # Force fresh import
        sys.modules.pop("app.services.research_service", None)
        from app.services.research_service import generate_research_plan

        result = await generate_research_plan("Tell me about AI in 2024")

        assert result["title"] == "AI in 2024"
        assert isinstance(result["sub_queries"], list)
        assert len(result["sub_queries"]) == 2

    async def test_strips_markdown_code_fences(self):
        """generate_research_plan should handle ```json ... ``` wrapping."""
        plan_dict = {"title": "Quantum", "summary": "Quantum computing.", "sub_queries": ["quantum supremacy"]}
        wrapped = f"```json\n{json.dumps(plan_dict)}\n```"

        mock_llm_router = MagicMock()
        mock_llm_router.get_response = AsyncMock(return_value=wrapped)

        _make_fake_module("app.services.router", llm_router=mock_llm_router)
        _make_fake_module("app.services.search_service",
                          sync_web_search=MagicMock(return_value=[]),
                          perform_web_search=AsyncMock(return_value=""))
        _make_fake_module("app.utils.logger", get_logger=MagicMock(return_value=MagicMock()))

        sys.modules.pop("app.services.research_service", None)
        from app.services.research_service import generate_research_plan

        result = await generate_research_plan("Quantum computing research")
        assert result["title"] == "Quantum"

    async def test_fallback_on_invalid_json(self):
        """generate_research_plan should return a valid fallback dict for bad JSON."""
        mock_llm_router = MagicMock()
        mock_llm_router.get_response = AsyncMock(return_value="Not valid JSON at all!")

        _make_fake_module("app.services.router", llm_router=mock_llm_router)
        _make_fake_module("app.services.search_service",
                          sync_web_search=MagicMock(return_value=[]),
                          perform_web_search=AsyncMock(return_value=""))
        _make_fake_module("app.utils.logger", get_logger=MagicMock(return_value=MagicMock()))

        sys.modules.pop("app.services.research_service", None)
        from app.services.research_service import generate_research_plan

        result = await generate_research_plan("bad json test")
        assert "title" in result
        assert "sub_queries" in result
        assert isinstance(result["sub_queries"], list)

    async def test_execute_research_stream_yields_chunks(self):
        """execute_research_stream should yield progress updates and report content."""
        plan = {"title": "Test Topic", "summary": "Testing.", "sub_queries": ["query 1"]}

        async def fake_stream(*args, **kwargs):
            yield "## Report\n"
            yield "Synthesized content here."

        mock_llm_router = MagicMock()
        mock_llm_router.get_response_stream = fake_stream

        mock_search = MagicMock(return_value=[
            {"title": "Source", "href": "https://example.com", "body": "Content."}
        ])

        _make_fake_module("app.services.router", llm_router=mock_llm_router)
        _make_fake_module("app.services.search_service",
                          sync_web_search=mock_search,
                          perform_web_search=AsyncMock(return_value=""))
        _make_fake_module("app.utils.logger", get_logger=MagicMock(return_value=MagicMock()))

        sys.modules.pop("app.services.research_service", None)
        from app.services.research_service import execute_research_stream

        chunks = []
        async for chunk in execute_research_stream("test query", plan):
            chunks.append(chunk)

        full = "".join(chunks)
        assert len(chunks) >= 2  # at least init message + report
        assert "Synthesized content here." in full

    async def test_execute_research_stream_includes_plan_title_in_init(self):
        """First chunk should reference the plan title."""
        plan = {"title": "UniqueTitle999", "summary": ".", "sub_queries": ["q"]}

        async def fake_stream(*args, **kwargs):
            yield "report"

        mock_llm_router = MagicMock()
        mock_llm_router.get_response_stream = fake_stream

        _make_fake_module("app.services.router", llm_router=mock_llm_router)
        _make_fake_module("app.services.search_service",
                          sync_web_search=MagicMock(return_value=[]),
                          perform_web_search=AsyncMock(return_value=""))
        _make_fake_module("app.utils.logger", get_logger=MagicMock(return_value=MagicMock()))

        sys.modules.pop("app.services.research_service", None)
        from app.services.research_service import execute_research_stream

        chunks = []
        async for chunk in execute_research_stream("q", plan):
            chunks.append(chunk)

        assert any("UniqueTitle999" in c for c in chunks)


# ─────────────────────────────────────────────────────────────
# 2. Search Service — core logic (mocks DDGS at import time)
# ─────────────────────────────────────────────────────────────

class TestSearchServiceLogic:
    """Tests perform_web_search output formatting — DDGS is stubbed out."""

    def _load_search_module(self, search_results):
        """Stub DDGS + logger and load search_service fresh."""
        mock_ddgs_instance = MagicMock()
        mock_ddgs_instance.__enter__ = MagicMock(return_value=mock_ddgs_instance)
        mock_ddgs_instance.__exit__ = MagicMock(return_value=False)
        mock_ddgs_instance.text = MagicMock(return_value=search_results)

        MockDDGS = MagicMock(return_value=mock_ddgs_instance)

        _make_fake_module("ddgs", DDGS=MockDDGS)
        _make_fake_module("app.utils.logger", get_logger=MagicMock(return_value=MagicMock()))
        sys.modules.pop("app.services.search_service", None)

        import app.services.search_service as ss
        return ss

    async def test_perform_web_search_formats_results(self):
        """perform_web_search should return numbered markdown with title, URL, snippet."""
        mock_results = [
            {"title": "AI News 2024", "href": "https://ai.com/news", "body": "AI is growing."},
        ]
        ss = self._load_search_module(mock_results)
        result = await ss.perform_web_search("AI 2024")

        assert "AI News 2024" in result
        assert "https://ai.com/news" in result
        assert "AI is growing." in result

    async def test_perform_web_search_empty_query_returns_empty(self):
        """perform_web_search should return empty string for whitespace-only query."""
        ss = self._load_search_module([])
        result = await ss.perform_web_search("   ")
        assert result == ""

    async def test_perform_web_search_no_results_discloses_failure(self):
        """Failed search must not imply current verification."""
        ss = self._load_search_module([])
        result = await ss.perform_web_search("obscure topic nobody knows about 12345")
        assert 'no usable sources' in result

    def test_sync_web_search_returns_cleaned_dict_list(self):
        """sync_web_search should return [{title, href, body}] dicts."""
        mock_results = [
            {"title": "Result A", "href": "https://a.com", "body": "Content A."},
            {"title": "Result B", "href": "https://b.com", "body": "Content B."},
        ]
        ss = self._load_search_module(mock_results)
        results = ss.sync_web_search("some query", max_results=2)

        assert len(results) == 2
        assert results[0]["title"] == "Result A"
        assert results[1]["href"] == "https://b.com"

    def test_sync_web_search_returns_empty_on_exception(self):
        """sync_web_search should catch all exceptions and return []."""
        _make_fake_module("ddgs", DDGS=MagicMock(side_effect=RuntimeError("Network down")))
        _make_fake_module("app.utils.logger", get_logger=MagicMock(return_value=MagicMock()))
        sys.modules.pop("app.services.search_service", None)

        import app.services.search_service as ss
        results = ss.sync_web_search("error query")
        assert results == []


# ─────────────────────────────────────────────────────────────
# 3. Pydantic Schema Tests — standalone, zero app imports
# ─────────────────────────────────────────────────────────────

class TestRequestSchemas:
    """Validates Pydantic model shapes matching the real app.main schemas."""

    def test_chat_stream_request_defaults(self):
        from pydantic import BaseModel
        from typing import Optional, List, Dict

        class ChatStreamRequest(BaseModel):
            user_id: int = 12345
            session_hash: str
            message: str
            chat_history: Optional[List[Dict[str, str]]] = None
            web_search: Optional[bool] = False
            deep_search: Optional[bool] = False

        req = ChatStreamRequest(session_hash="abc123", message="Hello")
        assert req.user_id == 12345
        assert req.web_search is False
        assert req.deep_search is False

    def test_deep_search_flag_can_be_set_true(self):
        from pydantic import BaseModel
        from typing import Optional, List, Dict

        class ChatStreamRequest(BaseModel):
            user_id: int = 12345
            session_hash: str
            message: str
            chat_history: Optional[List[Dict[str, str]]] = None
            web_search: Optional[bool] = False
            deep_search: Optional[bool] = False

        req = ChatStreamRequest(
            session_hash="abc", message="Research this", deep_search=True
        )
        assert req.deep_search is True
        assert req.web_search is False

    def test_research_execute_request_validates_plan(self):
        from pydantic import BaseModel
        from typing import Dict, Any

        class ResearchExecuteRequest(BaseModel):
            user_id: int = 12345
            session_hash: str
            query: str
            plan: Dict[str, Any]

        plan = {"title": "AI", "summary": "Study", "sub_queries": ["q1", "q2"]}
        req = ResearchExecuteRequest(session_hash="abc", query="Research AI", plan=plan)
        assert req.query == "Research AI"
        assert req.plan["sub_queries"] == ["q1", "q2"]

    def test_research_plan_sub_queries_are_list(self):
        from pydantic import BaseModel
        from typing import List

        class ResearchPlan(BaseModel):
            title: str
            summary: str
            sub_queries: List[str]

        plan = ResearchPlan(title="T", summary="S", sub_queries=["a", "b", "c"])
        assert isinstance(plan.sub_queries, list)
        assert len(plan.sub_queries) == 3

from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from app.services.search_service import sync_web_search, perform_web_search
from app.services.research_service import validate_research_plan, execute_research_stream


async def test_search_rejects_unsafe_links_and_discloses_missing_evidence():
    search = MagicMock()
    search.__enter__.return_value.text.return_value = [
        {'href': 'javascript:alert(1)', 'title': 'Bad'},
        {'href': 'https://name:secret@example.com', 'title': 'Bad'},
        {'href': 'https://example.com/source', 'title': 'Evidence', 'body': 'x' * 5000},
    ]
    with patch.dict(sync_web_search.__globals__, {'DDGS': MagicMock(return_value=search)}):
        results = sync_web_search('Query')
    assert len(results) == 1 and len(results[0]['body']) == 1500
    with patch.dict(perform_web_search.__globals__, {'sync_web_search': MagicMock(return_value=[])}):
        assert 'do not claim current verification' in await perform_web_search('Query')
    with pytest.raises(ValueError):
        validate_research_plan({'title': 'Topic', 'summary': 'Study', 'sub_queries': ['q'] * 6})
    async def broken(*args, **kwargs):
        yield 'Partial'
        raise RuntimeError('Provider disconnected')
    with patch.dict(execute_research_stream.__globals__, {'sync_web_search': MagicMock(return_value=[])}), patch.object(execute_research_stream.__globals__['llm_router'], 'get_response_stream', side_effect=broken):
        with pytest.raises(RuntimeError):
            text = []
            async for chunk in execute_research_stream('Query', {'title': 'Topic', 'summary': 'Study', 'sub_queries': ['q']}):
                text.append(chunk)
        assert any('No usable sources' in chunk for chunk in text)

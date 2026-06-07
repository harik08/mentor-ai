import asyncio
from typing import List, Dict
from ddgs import DDGS
from app.utils.logger import get_logger

logger = get_logger(__name__)

def sync_web_search(query: str, max_results: int = 5) -> List[Dict[str, str]]:
    """
    Performs a synchronous DuckDuckGo search.
    """
    try:
        logger.info(f"Executing web search for query: '{query}'")
        with DDGS() as ddgs:
            # text query returns a generator of results
            results = ddgs.text(query, max_results=max_results)
            if not results:
                logger.info(f"No results found for query: '{query}'")
                return []
            
            cleaned_results = []
            for r in results:
                cleaned_results.append({
                    "title": r.get("title", "No Title"),
                    "href": r.get("href", ""),
                    "body": r.get("body", "")
                })
            logger.info(f"Found {len(cleaned_results)} search results for query: '{query}'")
            return cleaned_results
    except Exception as e:
        logger.error(f"DuckDuckGo search failed for query '{query}': {e}")
        return []

async def perform_web_search(query: str, max_results: int = 5) -> str:
    """
    Performs an asynchronous, non-blocking DuckDuckGo web search.
    Returns a formatted string containing markdown snippets and references.
    """
    if not query.strip():
        return ""
        
    # Offload the blocking sync search call to a thread pool
    results = await asyncio.to_thread(sync_web_search, query, max_results)
    
    if not results:
        return ""
    
    formatted_parts = []
    for idx, r in enumerate(results, start=1):
        part = f"[{idx}] Title: {r['title']}\nURL: {r['href']}\nSnippet: {r['body']}\n"
        formatted_parts.append(part)
        
    return "\n".join(formatted_parts)

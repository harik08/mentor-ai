import json
import asyncio
from typing import Dict, Any, AsyncGenerator
from app.services.router import llm_router
from app.services.search_service import sync_web_search
from app.utils.logger import get_logger

logger = get_logger(__name__)

async def generate_research_plan(query: str) -> Dict[str, Any]:
    """
    Analyzes the query and generates a structured research plan.
    """
    system_prompt = (
        "You are an expert Research Planner. Given the user's query, "
        "formulate a structured deep research plan. Your response must be purely valid JSON. "
        "The JSON should have the following structure:\n"
        "{\n"
        '  "title": "A short title for the research topic",\n'
        '  "summary": "A brief summary of what you intend to research",\n'
        '  "sub_queries": ["search query 1", "search query 2", "search query 3"]\n'
        "}"
    )
    
    try:
        response = await llm_router.get_response(query, system_prompt)
        # Extract json if wrapped in markdown
        if "```json" in response:
            response = response.split("```json")[1].split("```")[0]
        elif "```" in response:
            response = response.split("```")[1].split("```")[0]
            
        return json.loads(response.strip())
    except Exception as e:
        logger.error(f"Failed to generate research plan: {e}")
        return {
            "title": "Deep Research",
            "summary": "Execute a comprehensive search and analysis.",
            "sub_queries": [query]
        }

async def execute_research_stream(query: str, plan: Dict[str, Any]) -> AsyncGenerator[str, None]:
    """
    Executes the research plan using concurrent web searches and streams the synthesized report.
    """
    yield f"Initiating research for: {plan.get('title', 'Topic')}...\n\n"
    
    sub_queries = plan.get("sub_queries", [query])
    all_results = []
    
    # 1. Execute all sub-queries concurrently
    async def fetch_search(sq: str):
        try:
            return await asyncio.to_thread(sync_web_search, sq, max_results=3)
        except Exception as e:
            logger.error(f"Search failed for '{sq}': {e}")
            return []
            
    tasks = [fetch_search(sq) for sq in sub_queries]
    results_lists = await asyncio.gather(*tasks)
    
    # 2. Flatten and deduplicate results
    seen_hrefs = set()
    formatted_context_parts = []
    
    for r_list in results_lists:
        for r in r_list:
            if r["href"] not in seen_hrefs:
                seen_hrefs.add(r["href"])
                formatted_context_parts.append(
                    f"Source: {r['title']} ({r['href']})\nContent: {r['body']}\n"
                )
                
    compiled_context = "\n".join(formatted_context_parts)
    yield "Compiled information from multiple sources. Synthesizing final report...\n\n"
    
    # 3. Synthesize the final report using the LLM router
    system_prompt = (
        "You are an expert Research Analyst. Given the user's original query and "
        "the raw compiled search results, write a highly structured, comprehensive, "
        "and accurate research report. Use markdown formatting, bullet points, and "
        "proper headings. Cite your sources inline where appropriate based on the provided context."
    )
    
    user_prompt = f"Original Query: {query}\n\nSearch Context:\n{compiled_context}"
    
    try:
        async for chunk in llm_router.get_response_stream(user_prompt, system_prompt):
            yield chunk
    except Exception as e:
        logger.error(f"Error streaming research synthesis: {e}")
        yield "\n\nAn error occurred while finalizing the research report."

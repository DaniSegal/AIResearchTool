"""Searcher: runs one web search and returns a summary with real sources."""

from agents import Agent, ModelSettings, Runner, WebSearchTool

import config
from contracts import MOCK_TITLE_PREFIX, SearchResult, SearchStatus, Source

INSTRUCTIONS = """
You are a research assistant. Search the web for the given term and write a concise
summary of the results: 2-3 paragraphs, under 300 words. Reply only with the summary.
"""

search_agent = Agent(
    name="Searcher",
    instructions=INSTRUCTIONS,
    tools=[WebSearchTool()],
    model=config.MODEL_NAME,
    model_settings=ModelSettings(tool_choice="required"),
)


def find_sources(items: list, query: str) -> list[Source]:
    """Sources come only from url_citation annotations of the search output."""
    sources: dict[str, Source] = {}
    for item in items:
        if item.type != "message_output_item":
            continue
        for part in item.raw_item.content:
            for note in getattr(part, "annotations", None) or []:
                if note.type == "url_citation" and note.url not in sources:
                    # source_id stays "" here; the search tool numbers it from the research state
                    sources[note.url] = Source(source_id="", title=note.title, url=note.url, query=query)
    return list(sources.values())


def mock_search(query: str) -> SearchResult:
    if "mock-fail" in query:
        return SearchResult(query=query, status=SearchStatus.failed, summary="", sources=[], error="MOCK failure")
    if "mock-empty" in query:
        return SearchResult(query=query, status=SearchStatus.empty, summary="MOCK: nothing found.", sources=[])
    slug = "-".join(query.lower().split())
    sources = [
        Source(source_id="", title=f"{MOCK_TITLE_PREFIX} {name} on {query}", url=f"https://example.com/mock/{slug}-{name}", query=query)
        for name in ("one", "two")
    ]
    return SearchResult(query=query, status=SearchStatus.ok, summary=f"MOCK: findings about {query}.", sources=sources)


async def search_once(query: str) -> SearchResult:
    result = await Runner.run(search_agent, query, max_turns=config.MAX_AGENT_TURNS)
    summary = str(result.final_output or "")
    sources = find_sources(result.new_items, query)
    status = SearchStatus.ok if summary and sources else SearchStatus.empty
    return SearchResult(query=query, status=status, summary=summary, sources=sources)


async def run_search(query: str) -> SearchResult:
    if config.SEARCH_MODE == "mock":
        return mock_search(query)
    error = ""
    for _ in range(config.MAX_SEARCH_RETRIES + 1):
        try:
            return await search_once(query)
        except Exception as problem:
            error = str(problem) or type(problem).__name__
    return SearchResult(query=query, status=SearchStatus.failed, summary="", sources=[], error=error)

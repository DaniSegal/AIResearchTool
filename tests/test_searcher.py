import asyncio
from types import SimpleNamespace

import pytest

import config
import searcher
from contracts import SearchStatus


def fake_note(url, title="T", kind="url_citation"):
    return SimpleNamespace(type=kind, url=url, title=title)


def fake_message(*notes):
    part = SimpleNamespace(annotations=list(notes))
    return SimpleNamespace(type="message_output_item", raw_item=SimpleNamespace(content=[part]))


def test_find_sources_dedupes_and_ignores_other_items():
    items = [
        SimpleNamespace(type="tool_call_item", raw_item=None),
        fake_message(fake_note("https://a.com"), fake_note("https://a.com"), fake_note("file-1", kind="file_citation")),
        fake_message(fake_note("https://b.com")),
    ]
    sources = searcher.find_sources(items, "q")
    assert [source.url for source in sources] == ["https://a.com", "https://b.com"]
    assert all(source.source_id == "" and source.query == "q" for source in sources)


@pytest.fixture
def mock_mode(monkeypatch):
    monkeypatch.setattr(config, "SEARCH_MODE", "mock")


def test_mock_ok(mock_mode):
    result = asyncio.run(searcher.run_search("solar power"))
    assert result.status == SearchStatus.ok
    assert result.summary.startswith("MOCK:")
    assert len(result.sources) == 2
    assert all(s.title.startswith("MOCK") and s.url.startswith("https://example.com/mock/") for s in result.sources)


def test_mock_empty(mock_mode):
    result = asyncio.run(searcher.run_search("mock-empty topic"))
    assert result.status == SearchStatus.empty and result.sources == []


def test_mock_failed(mock_mode):
    result = asyncio.run(searcher.run_search("mock-fail topic"))
    assert result.status == SearchStatus.failed and result.error and result.summary == ""


def test_real_mode_retries_then_fails(monkeypatch):
    monkeypatch.setattr(config, "SEARCH_MODE", "real")
    calls = []

    async def fake_search_once(query):
        calls.append(query)
        raise RuntimeError("boom")

    monkeypatch.setattr(searcher, "search_once", fake_search_once)
    result = asyncio.run(searcher.run_search("x"))
    assert result.status == SearchStatus.failed and result.error == "boom"
    assert len(calls) == config.MAX_SEARCH_RETRIES + 1


def test_importing_planner_and_writer_is_safe():
    import planner, writer
    assert planner.planner_agent and writer.writer_agent

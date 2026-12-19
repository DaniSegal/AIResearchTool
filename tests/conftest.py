"""Shared test setup: mock search, a temp log folder, fake planner and writer, a fresh engine."""

import pytest

import config
import planner
import writer
from engine import ResearchEngine
from fakes import FAKE_PLAN, FAKE_REPORT
from store import ResearchStore


@pytest.fixture(autouse=True)
def mock_world(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "SEARCH_MODE", "mock")
    monkeypatch.setattr(config, "LOG_FOLDER", str(tmp_path / "logs"))
    monkeypatch.setattr(config, "RESULTS_FOLDER", str(tmp_path / "results"))

    async def fake_make_plan(request_text):
        return FAKE_PLAN

    async def fake_write_report(report_input):
        return FAKE_REPORT

    monkeypatch.setattr(planner, "make_plan", fake_make_plan)
    monkeypatch.setattr(writer, "write_report", fake_write_report)


@pytest.fixture
def engine_for_scenarios():
    return ResearchEngine(ResearchStore())

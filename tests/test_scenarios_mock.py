"""MOCK: search results are fake (SEARCH_MODE=mock); the manager is a scripted fake.

Scenarios 5 and 6 of the assignment, run on the real engine and the real tools."""

import asyncio
from pathlib import Path

import pytest
from agents.exceptions import MaxTurnsExceeded

import config
import engine
import tools
from contracts import QuestionKind, SearchStatus
from engine import RejectedAction
from evidence import state_path
from state import Status
from tool_log import read_tool_log

from fakes import FAKE_PLAN


def use_fake_manager(monkeypatch, fake):
    monkeypatch.setattr(engine, "run_manager", fake)


def approve_plan(research):
    research.plan, research.plan_version, research.approved_plan_version = FAKE_PLAN, 1, 1


async def fake_asks_question(research):
    tools.ask_user(research, "why", QuestionKind.clarify, "ctx", ["which year?"], [])
    return research.history + [{"role": "assistant", "content": "asked"}]


def fake_searches_then_reports(queries):
    async def fake_manager(research):
        approve_plan(research)
        await tools.search_web(research, "why", queries)
        await tools.write_report(research, "why")
        return research.history

    return fake_manager


async def start(engine_under_test, request):
    research = engine_under_test.create(request)
    return await engine_under_test.run(research.research_id)


async def test_scenario_5_two_conversations_and_resume(engine_for_scenarios, monkeypatch):
    runner = engine_for_scenarios
    use_fake_manager(monkeypatch, fake_asks_question)
    conversation_a = await start(runner, "topic A")
    assert conversation_a.status == Status.waiting

    use_fake_manager(monkeypatch, fake_searches_then_reports(["b-query"]))
    conversation_b = await start(runner, "topic B")
    assert conversation_b.status == Status.done

    use_fake_manager(monkeypatch, fake_searches_then_reports(["a-query"]))
    await runner.run(runner.answer(conversation_a.research_id, "q1", "2024").research_id)
    assert conversation_a.status == Status.done
    assert [finding.query for finding in conversation_a.findings] == ["a-query"]
    assert all("b-query" not in source.url and source.query == "a-query" for source in conversation_a.all_sources())
    assert "b-query" not in conversation_a.report.markdown_report
    assert len(conversation_a.answers) == 1
    answer_messages = [message for message in conversation_a.history if "Answer to q1" in str(message)]
    assert len(answer_messages) == 1 and conversation_a.history[0]["content"] == "topic A"

    history_before = list(conversation_a.history)
    with pytest.raises(RejectedAction, match="already answered"):  # a repeated click
        runner.answer(conversation_a.research_id, "q1", "2024")
    assert len(conversation_a.answers) == 1 and conversation_a.history == history_before
    assert [finding.query for finding in conversation_b.findings] == ["b-query"]
    assert conversation_b.answers == []


async def test_scenario_6_search_failure_and_empty_are_recorded(engine_for_scenarios, monkeypatch):
    queries = ["good topic", "mock-fail topic", "mock-empty topic"]
    use_fake_manager(monkeypatch, fake_searches_then_reports(queries))
    research = await start(engine_for_scenarios, "req")

    statuses = {finding.query: finding.status for finding in research.findings}
    assert statuses == {
        "good topic": SearchStatus.ok,
        "mock-fail topic": SearchStatus.failed,
        "mock-empty topic": SearchStatus.empty,
    }
    assert [f.error for f in research.findings if f.status == SearchStatus.failed] == ["MOCK failure"]
    assert research.status == Status.done
    markdown = research.report.markdown_report
    gaps = markdown.split("## Information gaps")[1].split("## Sources")[0]
    assert 'Search "mock-fail topic" failed: MOCK failure' in gaps
    assert 'Search "mock-empty topic" returned no results' in gaps
    assert "[S99]" not in markdown and "[S1] [MOCK" in markdown  # unknown citation removed, real one listed
    write_line = [line for line in read_tool_log(research.research_id) if line["tool"] == "write_report"][0]
    assert "short_summary" in write_line["output_summary"]


async def test_scenario_6_no_fake_success_without_results(engine_for_scenarios, monkeypatch):
    outputs = []

    async def fake_manager(research):
        approve_plan(research)
        await tools.search_web(research, "why", ["mock-fail one", "mock-fail two"])
        outputs.append(await tools.write_report(research, "why"))
        return research.history

    use_fake_manager(monkeypatch, fake_manager)
    research = await start(engine_for_scenarios, "req")
    assert outputs[0].startswith("REFUSED")
    assert research.report is None and research.status == Status.failed
    assert "So far:" in research.status_message and "2 searches" in research.status_message


async def test_scenario_6_search_limit(engine_for_scenarios, monkeypatch):
    monkeypatch.setattr(config, "MAX_SEARCHES", 3)
    attempts = []

    async def fake_keeps_searching(research):
        approve_plan(research)
        for number in range(100):
            output = await tools.search_web(research, "why", [f"topic {number}"])
            attempts.append(output)
            if output.startswith("REFUSED"):
                break
        return research.history

    use_fake_manager(monkeypatch, fake_keeps_searching)
    research = await start(engine_for_scenarios, "req")
    # the real loop bound is MAX_MANAGER_TURNS; this fake manager just stops at the first refusal
    assert research.search_count == 3 and len(attempts) == 4
    assert "search limit" in attempts[-1]
    assert research.status == Status.failed and research.report is None


async def test_scenario_6_step_limit(engine_for_scenarios, monkeypatch):
    async def fake_runs_out_of_steps(research):
        raise MaxTurnsExceeded("too many steps")

    use_fake_manager(monkeypatch, fake_runs_out_of_steps)
    research = await start(engine_for_scenarios, "req")
    assert research.status == Status.failed
    assert "used up its steps" in research.status_message and "So far:" in research.status_message


async def test_scenario_6_cancel_while_waiting(engine_for_scenarios, monkeypatch):
    use_fake_manager(monkeypatch, fake_asks_question)
    research = await start(engine_for_scenarios, "req")
    engine_for_scenarios.cancel(research.research_id)
    assert research.status == Status.cancelled and research.pending_question is None
    assert (await tools.search_web(research, "why", ["x"])).startswith("REFUSED")
    assert (await tools.write_report(research, "why")).startswith("REFUSED")
    assert research.findings == [] and research.report is None and research.search_count == 0
    assert Path(state_path(research.research_id)).exists()


async def test_scenario_6_cancel_while_running(engine_for_scenarios, monkeypatch):
    started = asyncio.Event()

    async def fake_slow_manager(research):
        approve_plan(research)
        started.set()
        await asyncio.sleep(10)
        await tools.search_web(research, "why", ["too late"])
        return research.history

    use_fake_manager(monkeypatch, fake_slow_manager)
    research = engine_for_scenarios.create("req")
    task = asyncio.create_task(engine_for_scenarios.run(research.research_id))
    await started.wait()
    engine_for_scenarios.cancel(research.research_id)
    await asyncio.wait_for(task, timeout=2)
    assert research.status == Status.cancelled
    assert (await tools.search_web(research, "why", ["x"])).startswith("REFUSED")
    assert research.findings == [] and research.report is None and research.search_count == 0
    with pytest.raises(RejectedAction):
        engine_for_scenarios.cancel(research.research_id)


async def test_scenario_6_manager_gives_up_after_repeated_refusals(engine_for_scenarios, monkeypatch):
    monkeypatch.setattr(config, "MAX_SEARCHES", 1)

    async def fake_keeps_trying(research):
        approve_plan(research)
        for number in range(3):
            await tools.search_web(research, "why", [f"topic {number}"])
        raise MaxTurnsExceeded("too many steps")

    use_fake_manager(monkeypatch, fake_keeps_trying)
    research = await start(engine_for_scenarios, "req")
    assert research.status == Status.failed and research.report is None
    assert "used up its steps" in research.status_message

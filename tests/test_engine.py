import asyncio

import pytest
from agents.exceptions import MaxTurnsExceeded

import config
import engine
import planner
import tools
import writer
from contracts import PlannedSearch, Plan, QuestionKind, Report
from engine import RejectedAction, ResearchEngine
from state import Status
from store import ResearchStore

FAKE_PLAN = Plan(research_question="fake question", topics=["a"], searches=[PlannedSearch(query="q", reason="r")])
FAKE_REPORT = Report(short_summary="fake summary", markdown_report="# fake", follow_up_questions=[])


@pytest.fixture(autouse=True)
def setup(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "SEARCH_MODE", "mock")
    monkeypatch.setattr(config, "LOG_FOLDER", str(tmp_path))

    async def fake_make_plan(request_text):
        return FAKE_PLAN

    async def fake_write_report(report_input):
        return FAKE_REPORT

    monkeypatch.setattr(planner, "make_plan", fake_make_plan)
    monkeypatch.setattr(writer, "write_report", fake_write_report)


def use_fake_manager(monkeypatch, fake):
    monkeypatch.setattr(engine, "run_manager", fake)


async def fake_asks_clarify(research):
    tools.ask_user(research, "why", QuestionKind.clarify, "ctx", ["which year?"], [])
    return research.history + [{"role": "assistant", "content": "asked"}]


async def fake_plans_and_asks_approval(research):
    await tools.plan_research(research, "why", "req", "none")
    tools.ask_user(research, "why", QuestionKind.plan_approval, "plan", ["ok?"], [])
    return research.history


async def fake_searches_and_reports(research):
    await tools.search_web(research, "why", ["a", "b"])
    await tools.write_report(research, "why")
    return research.history


async def fake_does_nothing(research):
    return research.history


async def create_and_run(engine, request):
    research = engine.create(request)
    return await engine.run_new(research.research_id)


@pytest.fixture
def store():
    return ResearchStore()


@pytest.fixture
def engine_under_test(store):
    return ResearchEngine(store)


async def test_start_waits_then_answer_resumes(engine_under_test, monkeypatch):
    use_fake_manager(monkeypatch, fake_asks_clarify)
    research = await create_and_run(engine_under_test, "req")
    assert research.status == Status.waiting and research.pending_question.question_id == "q1"
    research.search_count, research.findings = 3, []

    use_fake_manager(monkeypatch, fake_searches_and_reports_after_approval)
    research.approved_plan_version = 0
    await engine_under_test.answer(research.research_id, "q1", "2024")
    assert research.answers[0].answer == "2024"
    assert any("Answer to q1: 2024" in str(message) for message in research.history)
    assert research.question_rounds == 1 and research.search_count >= 3


async def fake_searches_and_reports_after_approval(research):
    research.plan, research.plan_version, research.approved_plan_version = FAKE_PLAN, 1, 1
    return await fake_searches_and_reports(research)


async def test_search_results_survive_resume(engine_under_test, monkeypatch):
    use_fake_manager(monkeypatch, fake_searches_and_reports_after_approval)
    research = await create_and_run(engine_under_test, "req")
    assert research.status == Status.done and len(research.findings) == 2


async def test_double_click_and_wrong_id_rejected(engine_under_test, monkeypatch):
    use_fake_manager(monkeypatch, fake_asks_clarify)
    research = await create_and_run(engine_under_test, "req")
    with pytest.raises(RejectedAction, match="not the open question"):
        await engine_under_test.answer(research.research_id, "q9", "x")
    use_fake_manager(monkeypatch, fake_does_nothing)
    await engine_under_test.answer(research.research_id, "q1", "x")
    with pytest.raises(RejectedAction, match="q1 is already answered"):
        await engine_under_test.answer(research.research_id, "q1", "x again")
    assert len(research.answers) == 1


async def test_empty_input_rejected(engine_under_test, monkeypatch):
    with pytest.raises(RejectedAction):
        await create_and_run(engine_under_test, "  ")
    use_fake_manager(monkeypatch, fake_asks_clarify)
    research = await create_and_run(engine_under_test, "req")
    with pytest.raises(RejectedAction):
        await engine_under_test.answer(research.research_id, "q1", " ")
    assert research.pending_question is not None


async def test_approve_plan_only_for_plan_approval(engine_under_test, monkeypatch):
    use_fake_manager(monkeypatch, fake_asks_clarify)
    research = await create_and_run(engine_under_test, "req")
    with pytest.raises(RejectedAction):
        await engine_under_test.approve_plan(research.research_id, "q1")

    use_fake_manager(monkeypatch, fake_plans_and_asks_approval)
    research = await create_and_run(engine_under_test, "req2")
    use_fake_manager(monkeypatch, fake_does_nothing)
    await engine_under_test.approve_plan(research.research_id, "q1")
    assert research.approved_plan_version == research.plan_version == 1
    assert research.answers[0].answer == "Approved plan version 1"


async def test_continue_with_assumptions(engine_under_test, monkeypatch):
    use_fake_manager(monkeypatch, fake_plans_and_asks_approval)
    research = await create_and_run(engine_under_test, "req")
    with pytest.raises(RejectedAction):
        await engine_under_test.continue_with_assumptions(research.research_id, "q1")
    assert research.approved_plan_version == 0

    use_fake_manager(monkeypatch, fake_asks_clarify)
    research = await create_and_run(engine_under_test, "req2")
    use_fake_manager(monkeypatch, fake_does_nothing)
    await engine_under_test.continue_with_assumptions(research.research_id, "q1")
    assert research.answers[0].answer == "Continue with explicit assumptions"


async def test_concurrent_run_rejected(engine_under_test, store, monkeypatch):
    use_fake_manager(monkeypatch, fake_asks_clarify)
    research = await create_and_run(engine_under_test, "req")
    async with store.lock_for(research.research_id):
        with pytest.raises(RejectedAction, match="already running"):
            await engine_under_test._run(research)


async def test_answer_rejected_while_run_holds_lock(engine_under_test, store, monkeypatch):
    use_fake_manager(monkeypatch, fake_asks_clarify)
    research = await create_and_run(engine_under_test, "req")
    async with store.lock_for(research.research_id):
        with pytest.raises(RejectedAction, match="already running"):
            await engine_under_test.answer(research.research_id, "q1", "late")
    assert research.answers == [] and research.pending_question.question_id == "q1"


async def test_question_limit_without_approval_fails_with_summary(engine_under_test, monkeypatch):
    async def fake_asks_too_much(research):
        research.question_rounds = config.MAX_QUESTION_ROUNDS
        tools.ask_user(research, "why", QuestionKind.clarify, "ctx", ["more?"], [])
        return research.history

    use_fake_manager(monkeypatch, fake_asks_too_much)
    research = await create_and_run(engine_under_test, "req")
    assert research.status == Status.failed
    assert "question limit" in research.status_message and "So far:" in research.status_message


async def test_manager_errors_fail_with_summary(engine_under_test, monkeypatch):
    for error in (MaxTurnsExceeded("too many"), RuntimeError("boom")):
        async def fake_raises(research, error=error):
            raise error

        use_fake_manager(monkeypatch, fake_raises)
        research = await create_and_run(engine_under_test, "req")
        assert research.status == Status.failed
        assert "searches used" in research.status_message


async def test_no_report_and_no_question_fails(engine_under_test, monkeypatch):
    use_fake_manager(monkeypatch, fake_does_nothing)
    research = await create_and_run(engine_under_test, "req")
    assert research.status == Status.failed
    assert "without a report or a question" in research.status_message


async def test_cancel_stops_tools(engine_under_test, monkeypatch):
    use_fake_manager(monkeypatch, fake_asks_clarify)
    research = await create_and_run(engine_under_test, "req")
    engine_under_test.cancel(research.research_id)
    assert research.status == Status.cancelled and research.pending_question is None
    assert (await tools.search_web(research, "why", ["x"])).startswith("REFUSED")
    with pytest.raises(RejectedAction):
        engine_under_test.cancel(research.research_id)


async def test_cancel_during_run_stays_cancelled(engine_under_test, monkeypatch):
    async def fake_cancelled_midway(research):
        engine_under_test.cancel(research.research_id)
        return research.history

    use_fake_manager(monkeypatch, fake_cancelled_midway)
    research = await create_and_run(engine_under_test, "req")
    assert research.status == Status.cancelled


async def test_two_researches_stay_separate(engine_under_test, monkeypatch):
    use_fake_manager(monkeypatch, fake_searches_and_reports_after_approval)
    first = await create_and_run(engine_under_test, "one")
    use_fake_manager(monkeypatch, fake_asks_clarify)
    second = await create_and_run(engine_under_test, "two")
    assert len(first.findings) == 2 and second.findings == []
    assert first.history != second.history


async def test_create_shows_working_before_run(engine_under_test):
    research = engine_under_test.create("req")
    assert research.status == Status.working and research.history[0]["content"] == "req"

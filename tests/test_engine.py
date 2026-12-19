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
from tool_log import read_tool_log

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
    return await engine.run(research.research_id)


async def run_after(engine, research):
    """answer/approve_plan/continue_with_assumptions only accept; this then runs the manager."""
    return await engine.run(research.research_id)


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
    await run_after(engine_under_test, engine_under_test.answer(research.research_id, "q1", "2024"))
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
        await run_after(engine_under_test, engine_under_test.answer(research.research_id, "q9", "x"))
    use_fake_manager(monkeypatch, fake_does_nothing)
    await run_after(engine_under_test, engine_under_test.answer(research.research_id, "q1", "x"))
    with pytest.raises(RejectedAction, match="q1 is already answered"):
        await run_after(engine_under_test, engine_under_test.answer(research.research_id, "q1", "x again"))
    assert len(research.answers) == 1


async def test_empty_input_rejected(engine_under_test, monkeypatch):
    with pytest.raises(RejectedAction):
        await create_and_run(engine_under_test, "  ")
    use_fake_manager(monkeypatch, fake_asks_clarify)
    research = await create_and_run(engine_under_test, "req")
    with pytest.raises(RejectedAction):
        await run_after(engine_under_test, engine_under_test.answer(research.research_id, "q1", " "))
    assert research.pending_question is not None


async def test_approve_plan_only_for_plan_approval(engine_under_test, monkeypatch):
    use_fake_manager(monkeypatch, fake_asks_clarify)
    research = await create_and_run(engine_under_test, "req")
    with pytest.raises(RejectedAction):
        await run_after(engine_under_test, engine_under_test.approve_plan(research.research_id, "q1"))

    use_fake_manager(monkeypatch, fake_plans_and_asks_approval)
    research = await create_and_run(engine_under_test, "req2")
    use_fake_manager(monkeypatch, fake_does_nothing)
    await run_after(engine_under_test, engine_under_test.approve_plan(research.research_id, "q1"))
    assert research.approved_plan_version == research.plan_version == 1
    assert research.answers[0].answer == "Approved plan version 1"


async def test_continue_with_assumptions(engine_under_test, monkeypatch):
    use_fake_manager(monkeypatch, fake_plans_and_asks_approval)
    research = await create_and_run(engine_under_test, "req")
    with pytest.raises(RejectedAction):
        await run_after(engine_under_test, engine_under_test.continue_with_assumptions(research.research_id, "q1"))
    assert research.approved_plan_version == 0

    use_fake_manager(monkeypatch, fake_asks_clarify)
    research = await create_and_run(engine_under_test, "req2")
    use_fake_manager(monkeypatch, fake_does_nothing)
    await run_after(engine_under_test, engine_under_test.continue_with_assumptions(research.research_id, "q1"))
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
            await run_after(engine_under_test, engine_under_test.answer(research.research_id, "q1", "late"))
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
        assert "searches (limit" in research.status_message


async def test_no_report_and_no_question_fails(engine_under_test, monkeypatch):
    use_fake_manager(monkeypatch, fake_does_nothing)
    research = await create_and_run(engine_under_test, "req")
    assert research.status == Status.failed
    assert "without a report or a question" in research.status_message


async def fake_replies_in_text(research):
    reply = {"role": "assistant", "content": [{"type": "output_text", "text": "Which report do you mean?"}]}
    return research.history + [reply]


async def test_manager_text_reply_is_shown(engine_under_test, monkeypatch):
    use_fake_manager(monkeypatch, fake_replies_in_text)
    research = await create_and_run(engine_under_test, "summarize this report")
    assert research.status == Status.failed
    assert research.status_message.startswith("Which report do you mean?")
    assert "ended without a report" in research.status_message


async def test_cancel_stops_tools(engine_under_test, monkeypatch):
    use_fake_manager(monkeypatch, fake_asks_clarify)
    research = await create_and_run(engine_under_test, "req")
    engine_under_test.cancel(research.research_id)
    assert research.status == Status.cancelled and research.pending_question is None
    assert (await tools.search_web(research, "why", ["x"])).startswith("REFUSED")
    with pytest.raises(RejectedAction):
        engine_under_test.cancel(research.research_id)


async def test_cancel_before_the_task_starts_runs_nothing(engine_under_test, monkeypatch):
    use_fake_manager(monkeypatch, fake_searches_and_reports)
    research = engine_under_test.create("req")
    engine_under_test.cancel(research.research_id)
    await engine_under_test.run(research.research_id)
    assert research.status == Status.cancelled and research.findings == []


async def test_stop_really_stops_the_running_manager(engine_under_test, store, monkeypatch):
    started = asyncio.Event()
    finished_normally = []

    async def fake_slow_manager(research):
        research.current_step = "Searching the web"
        started.set()
        await asyncio.sleep(10)
        finished_normally.append(True)
        return [{"role": "user", "content": "should not be stored"}]

    use_fake_manager(monkeypatch, fake_slow_manager)
    research = engine_under_test.create("req")
    old_history = list(research.history)
    task = asyncio.create_task(engine_under_test.run(research.research_id))
    await started.wait()
    engine_under_test.cancel(research.research_id)
    await asyncio.wait_for(task, timeout=2)  # ends at once, no 10 second wait
    assert not finished_normally and not task.cancelled()
    assert research.status == Status.cancelled and research.current_step == ""
    assert research.history == old_history
    assert not store.lock_for(research.research_id).locked()
    assert engine_under_test.tasks == {}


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


def user_lines(research):
    return [(line["tool"], line["input"]["detail"]) for line in read_tool_log(research.research_id) if line["actor"] == "user"]


async def test_user_actions_are_logged_only_when_accepted(engine_under_test, monkeypatch):
    use_fake_manager(monkeypatch, fake_asks_clarify)
    research = await create_and_run(engine_under_test, "req")
    with pytest.raises(RejectedAction):
        await run_after(engine_under_test, engine_under_test.answer(research.research_id, "q9", "rejected"))
    with pytest.raises(RejectedAction):
        await run_after(engine_under_test, engine_under_test.approve_plan(research.research_id, "q1"))  # not a plan approval
    assert user_lines(research) == [("start", "req")]
    use_fake_manager(monkeypatch, fake_asks_clarify)
    await run_after(engine_under_test, engine_under_test.answer(research.research_id, "q1", "2024"))
    await run_after(engine_under_test, engine_under_test.continue_with_assumptions(research.research_id, "q2"))
    engine_under_test.cancel(research.research_id)
    assert [tool for tool, _ in user_lines(research)] == ["start", "answer", "continue_with_assumptions", "cancel"]
    assert read_tool_log(research.research_id)[0]["actor"] == "user"


async def test_approve_plan_is_logged(engine_under_test, monkeypatch):
    use_fake_manager(monkeypatch, fake_plans_and_asks_approval)
    research = await create_and_run(engine_under_test, "req")
    use_fake_manager(monkeypatch, fake_does_nothing)
    await run_after(engine_under_test, engine_under_test.approve_plan(research.research_id, "q1"))
    assert ("approve_plan", "Approved plan version 1") in user_lines(research)


async def test_current_step_set_during_tool_and_cleared_after(engine_under_test, monkeypatch):
    seen = []

    async def slow_search(query):
        seen.append(research_holder[0].current_step)
        return tools.SearchResult(query=query, status=tools.SearchStatus.ok, summary="s", sources=[])

    research_holder = [engine_under_test.create("req")]
    monkeypatch.setattr(tools.searcher, "run_search", slow_search)
    use_fake_manager(monkeypatch, fake_searches_and_reports_after_approval)
    await engine_under_test.run(research_holder[0].research_id)
    assert seen == ["Searching the web · 2 queries"] * 2
    assert research_holder[0].current_step == ""


async def test_current_step_cleared_when_manager_crashes(engine_under_test, monkeypatch):
    async def crash(research):
        research.current_step = "Writing the report"
        raise RuntimeError("boom")

    use_fake_manager(monkeypatch, crash)
    research = await create_and_run(engine_under_test, "req")
    assert research.current_step == ""

import pytest

import config
import planner
import tools
import writer
from contracts import PlannedSearch, Plan, QuestionKind, Report, SearchResult, SearchStatus
from state import ResearchState, Status
from tool_log import read_tool_log

FAKE_PLAN = Plan(research_question="fake question", topics=["a"], searches=[PlannedSearch(query="q", reason="r")])
FAKE_REPORT = Report(short_summary="fake summary", markdown_report="# fake", follow_up_questions=["next?"])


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


@pytest.fixture
def research():
    return ResearchState(research_id="r-test", original_request="req", updated_request="req")


@pytest.fixture
def approved(research):
    research.plan = FAKE_PLAN
    research.plan_version = 1
    research.approved_plan_version = 1
    return research


def ask(research, questions=("one?",)):
    return tools.ask_user(research, "why", QuestionKind.clarify, "ctx", list(questions), [])


async def test_search_refused_before_approval(research):
    await tools.plan_research(research, "why", "req", "none")
    assert (await tools.search_web(research, "why", ["x"])).startswith("REFUSED")
    research.approved_plan_version = research.plan_version
    assert not (await tools.search_web(research, "why", ["x"])).startswith("REFUSED")


async def test_new_plan_version_needs_new_approval(approved):
    await tools.plan_research(approved, "why", "req2", "none")
    assert approved.plan_version == 2 and approved.updated_request == "req2"
    assert (await tools.search_web(approved, "why", ["x"])).startswith("REFUSED")


async def test_refused_while_question_pending(approved):
    ask(approved)
    assert (await tools.search_web(approved, "why", ["x"])).startswith("REFUSED")
    assert (await tools.write_report(approved, "why")).startswith("REFUSED")


async def test_search_limit(approved, monkeypatch):
    monkeypatch.setattr(config, "MAX_SEARCHES", 2)
    assert (await tools.search_web(approved, "why", ["a", "b", "c"])).startswith("REFUSED")
    assert approved.search_count == 0
    await tools.search_web(approved, "why", ["a", "b"])
    assert "0 searches remain" in await tools.search_web(approved, "why", ["c"])


async def test_empty_queries_rejected(approved):
    assert (await tools.search_web(approved, "why", [])).startswith("ERROR")


async def test_failed_search_counted(approved):
    await tools.search_web(approved, "why", ["mock-fail x"])
    assert approved.search_count == 1
    assert approved.findings[0].status == SearchStatus.failed


async def test_source_ids_unique_across_batch(approved):
    await tools.search_web(approved, "why", ["one", "two"])
    ids = [source.source_id for source in approved.all_sources()]
    assert ids == ["S1", "S2", "S3", "S4"]


def test_invalid_question_does_not_use_up_a_question_id(research):
    ask(research, questions=("a?", "b?", "c?", "d?"))
    assert research.questions_asked == 0
    ask(research)
    assert research.pending_question.question_id == "q1"


def test_ask_user_log_line_carries_the_question_id(research):
    ask(research)
    line = [l for l in read_tool_log(research.research_id) if l["tool"] == "ask_user"][-1]
    assert line["input"]["question_id"] == "q1"


def test_ask_user_too_many_questions(research):
    assert ask(research, ["1?", "2?", "3?", "4?"]).startswith("ERROR")
    assert research.question_rounds == 0 and research.pending_question is None


def test_ask_user_sets_waiting_and_blocks_second(research):
    assert "Question q1 sent" in ask(research)
    assert research.status == Status.waiting and research.question_rounds == 1
    assert ask(research).startswith("REFUSED")


def test_ask_user_round_limit_after_approval(approved):
    approved.question_rounds = config.MAX_QUESTION_ROUNDS
    assert "continue with stated assumptions" in ask(approved)
    assert approved.status != Status.failed


def test_ask_user_round_limit_without_approval_ends_research(research):
    research.question_rounds = config.MAX_QUESTION_ROUNDS
    assert "the research ends" in ask(research)
    assert research.status == Status.failed and "question limit" in research.status_message


async def test_write_report_needs_ok_findings(approved):
    assert (await tools.write_report(approved, "why")).startswith("REFUSED")
    approved.findings.append(SearchResult(query="q", status=SearchStatus.failed, summary="", sources=[]))
    assert (await tools.write_report(approved, "why")).startswith("REFUSED")
    await tools.search_web(approved, "why", ["topic"])
    assert "fake summary" in await tools.write_report(approved, "why")
    assert approved.report == FAKE_REPORT


async def test_every_call_is_logged(approved):
    await tools.search_web(approved, "why", ["topic"])
    ask(approved)
    await tools.search_web(approved, "why", ["topic"])  # refused
    log = read_tool_log("r-test")
    assert [line["tool"] for line in log] == ["search_web", "ask_user", "search_web"]
    assert [line["succeeded"] for line in log] == [True, True, False]


def test_manager_tools_names():
    names = [tool.name for tool in tools.MANAGER_TOOLS]
    assert names == ["plan_research", "search_web", "write_report", "ask_user"]


async def test_tool_wrapper_through_sdk(research):
    import json
    from agents.tool_context import ToolContext

    arguments = json.dumps({"reason": "why", "kind": "clarify", "question_context": "c", "questions": ["a?"], "choices": []})
    context = ToolContext(research, tool_name="ask_user", tool_call_id="call-1", tool_arguments=arguments)
    output = await tools.ask_user_tool.on_invoke_tool(context, arguments)
    assert "Question q1 sent" in output
    assert research.status == Status.waiting
    assert "run_context" not in tools.ask_user_tool.params_json_schema["properties"]


async def test_planner_crash_is_logged_as_error(research, monkeypatch):
    async def broken_make_plan(request_text):
        raise RuntimeError("planner down")

    monkeypatch.setattr(planner, "make_plan", broken_make_plan)
    output = await tools.plan_research(research, "why", "req", "none")
    assert output.startswith("ERROR") and research.plan is None
    assert read_tool_log(research.research_id)[-1]["succeeded"] is False


def test_plan_approval_question_needs_a_plan(research):
    output = tools.ask_user(research, "why", QuestionKind.plan_approval, "ctx", ["ok?"], [])
    assert output.startswith("REFUSED") and research.pending_question is None


async def test_current_step_is_set_for_planning_and_writing(approved, monkeypatch):
    steps = []

    async def watching_plan(request_text):
        steps.append(approved.current_step)
        return FAKE_PLAN

    async def watching_report(report_input):
        steps.append(approved.current_step)
        return FAKE_REPORT

    monkeypatch.setattr(planner, "make_plan", watching_plan)
    monkeypatch.setattr(writer, "write_report", watching_report)
    await tools.plan_research(approved, "why", "req", "none")
    assert approved.current_step == ""
    approved.plan_version = approved.approved_plan_version = 2
    await tools.search_web(approved, "why", ["a"])
    await tools.write_report(approved, "why")
    assert steps == ["Planning the research", "Writing the report"] and approved.current_step == ""


async def test_refusal_does_not_set_current_step(research):
    await tools.search_web(research, "why", ["a"])
    assert research.current_step == ""
    assert read_tool_log("r-test")[-1]["actor"] == "manager"

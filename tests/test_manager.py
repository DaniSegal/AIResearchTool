from agents import RunContextWrapper

from contracts import Question, QuestionKind
from manager import manager_agent, should_stop
from state import ResearchState, Status


def make_research() -> ResearchState:
    return ResearchState(research_id="r-test", original_request="req", updated_request="req")


def test_run_stops_when_a_question_is_pending():
    research = make_research()
    research.pending_question = Question(
        question_id="q1", kind=QuestionKind.clarify, context="c", questions=["a?"]
    )
    result = should_stop(RunContextWrapper(context=research), [])
    assert result.is_final_output and "q1" in result.final_output


def test_run_continues_without_a_pending_question():
    result = should_stop(RunContextWrapper(context=make_research()), [])
    assert not result.is_final_output


def test_run_stops_when_cancelled_or_failed():
    for status in (Status.cancelled, Status.failed):
        research = make_research()
        research.status = status
        result = should_stop(RunContextWrapper(context=research), [])
        assert result.is_final_output and status.value in result.final_output


def test_manager_runs_one_tool_at_a_time():
    assert manager_agent.model_settings.parallel_tool_calls is False

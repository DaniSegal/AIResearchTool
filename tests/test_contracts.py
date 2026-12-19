import pytest
from pydantic import ValidationError

import config
from contracts import Plan, PlannedSearch, Question, QuestionKind, Report


def make_question(questions):
    return Question(
        question_id="q1", kind=QuestionKind.clarify, context="Need detail", questions=questions
    )


def test_question_accepts_one_to_max_questions():
    for count in range(1, config.MAX_QUESTIONS_PER_ROUND + 1):
        assert len(make_question(["why?"] * count).questions) == count


def test_question_rejects_no_questions():
    with pytest.raises(ValidationError):
        make_question([])


def test_question_rejects_too_many_questions():
    with pytest.raises(ValidationError):
        make_question(["why?"] * (config.MAX_QUESTIONS_PER_ROUND + 1))


def test_question_rejects_empty_string():
    with pytest.raises(ValidationError):
        make_question(["fine", "   "])


def test_question_choices_default_to_empty():
    assert make_question(["why?"]).choices == []


def test_plan_validates():
    plan = Plan(
        research_question="What is X?",
        topics=["history"],
        searches=[PlannedSearch(query="X history", reason="background")],
    )
    assert plan.searches[0].query == "X history"


def test_plan_rejects_missing_field():
    with pytest.raises(ValidationError):
        Plan(research_question="What is X?", topics=[])


def test_report_validates():
    report = Report(short_summary="Short", markdown_report="# Full", follow_up_questions=["More?"],
                    assumptions=[], limitations=[], information_gaps=[])
    assert report.follow_up_questions == ["More?"]

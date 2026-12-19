from contracts import (
    Plan, PlannedSearch, Question, QuestionKind, Report, SearchResult, SearchStatus, Source,
)
from state import ResearchState, Status
import views


def make_research() -> ResearchState:
    research = ResearchState(
        research_id="r-abc123", original_request="Compare solar and wind power", updated_request="x"
    )
    research.plan = Plan(
        research_question="Which is cheaper?",
        topics=["cost", "storage"],
        searches=[PlannedSearch(query="solar cost", reason="get prices")],
    )
    research.plan_version = 2
    return research


def test_status_words_and_progress():
    research = make_research()
    research.status = Status.waiting
    research.status_message = "Needs you"
    text = views.status_text(research)
    assert "Waiting for your answer" in text and "Needs you" in text and "plan version 2" in text


def test_question_text_empty_without_question():
    assert views.question_text(make_research()) == ""


def test_question_text_shows_plan_approval():
    research = make_research()
    research.pending_question = Question(
        question_id="q1", kind=QuestionKind.plan_approval, context="Please check",
        questions=["Approve?", "Change anything?"], choices=["yes", "no"],
    )
    text = views.question_text(research)
    for piece in ("q1", "Plan approval", "Please check", "1. Approve?", "2. Change anything?", "yes, no"):
        assert piece in text
    assert "solar cost" in text  # the stored plan's queries are shown, not only the manager's summary


def test_plan_text_shows_version_and_approval():
    research = make_research()
    assert "not approved" in views.plan_text(research)
    research.approved_plan_version = 2
    text = views.plan_text(research)
    assert "Plan version 2 (approved)" in text and "solar cost" in text and "get prices" in text
    assert "cost" in text and "Which is cheaper?" in text


def test_sources_text_groups_and_marks_problems():
    research = make_research()
    research.findings = [
        SearchResult(query="good", status=SearchStatus.ok, summary="s", sources=[
            Source(source_id="S1", title="Real page", url="http://real", query="good"),
            Source(source_id="S2", title="MOCK page", url="http://mock", query="good"),
        ]),
        SearchResult(query="bad", status=SearchStatus.failed, summary="", sources=[], error="timeout"),
    ]
    text = views.sources_text(research)
    assert "1 ok, 0 empty, 1 failed" in text
    assert "[S1] [Real page](http://real)" in text
    assert "[S2] [MOCK page](http://mock) (MOCK)" in text
    assert "failed: timeout" in text


def test_report_and_label():
    research = make_research()
    assert views.report_text(research) == ""
    research.report = Report(short_summary="s", markdown_report="# Done", follow_up_questions=[])
    assert views.report_text(research) == "# Done"
    assert views.research_label(research) == "r-abc123 · Compare solar and wind power · working"


def test_app_builds_without_launching():
    import app

    assert app.ui is not None
    assert len(app.render("")) == len(app.working_render())


def test_render_returns_shown_question_id():
    import app

    research = app.store.create("req")
    research.pending_question = Question(
        question_id="q7", kind=QuestionKind.clarify, context="c", questions=["why?"], choices=[]
    )
    assert app.render(research.research_id)[1] == "q7"
    assert app.empty_render()[1] == ""

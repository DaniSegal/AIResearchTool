from contracts import (
    Plan, PlannedSearch, Question, QuestionKind, Report, SearchResult, SearchStatus, Source,
)
from state import ResearchState, Status
import roadmap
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


def test_research_label_is_request_and_status():
    research = make_research()
    assert views.research_label(research) == "Compare solar and wind power · working"
    research.original_request = "x" * 60
    assert views.research_label(research) == "x" * 40 + " · working"


def test_app_builds_without_launching():
    import app

    assert app.ui is not None
    assert set(app.render("")) <= set(app.outputs)
    assert app.timer is not None


def test_render_returns_shown_question_id():
    import app

    research = app.store.create("req")
    research.pending_question = Question(
        question_id="q7", kind=QuestionKind.clarify, context="c", questions=["why?"], choices=[]
    )
    assert app.render(research.research_id)[app.shown_question_id] == "q7"
    assert app.render("")[app.shown_question_id] == ""


# ---- chat timeline and roadmap ----

def line(actor, tool, **extra):
    base = {"actor": actor, "tool": tool, "reason": "because", "input": {}, "output_summary": "",
            "succeeded": True, "plan_version": 0, "approved_plan_version": 0}
    return {**base, **extra}


PLAN_DICT = {
    "research_question": "Which is cheaper?", "topics": ["cost", "storage"],
    "searches": [{"query": "solar cost", "reason": "get prices"}],
}


def story():
    research = make_research()
    research.approved_plan_version = 2
    research.findings = [
        SearchResult(query="a", status=SearchStatus.ok, summary="s", sources=[
            Source(source_id="S1", title="MOCK page", url="http://m", query="a")]),
        SearchResult(query="b", status=SearchStatus.failed, summary="", sources=[], error="timeout"),
    ]
    research.pending_question = Question(
        question_id="q3", kind=QuestionKind.direction, context="Two directions", questions=["Which one?"], choices=["x", "y"]
    )
    log = [
        line("user", "start", input={"detail": "Compare <b>solar</b> and wind"}),
        line("manager", "ask_user", input={"kind": "clarify", "question_context": "Which country?", "questions": ["Where?"], "question_id": "q1"}),
        line("user", "answer", input={"detail": "Germany", "question_id": "q1"}),
        line("manager", "plan_research", plan_version=2, input={"plan": PLAN_DICT}),
        line("manager", "ask_user", input={"kind": "plan_approval", "question_id": "q2"}),
        line("user", "approve_plan", input={"detail": "Approved plan version 2", "question_id": "q2"}, approved_plan_version=2),
        line("manager", "search_web", input={"queries": ["a", "b"]}),
        line("manager", "write_report", succeeded=False, output_summary="REFUSED: plan is not approved <x>"),
        line("manager", "ask_user", input={"kind": "direction", "question_id": "q3"}),
    ]
    return research, log


def test_chat_messages_tell_the_story():
    research, log = story()
    research.current_step = "Writing the report"
    research.report = Report(short_summary="s", markdown_report="# Report", follow_up_questions=[],
                             assumptions=[], limitations=[], information_gaps=[])
    messages = views.chat_messages(research, log)
    texts = [(m["role"], m.get("metadata", {}).get("title"), m["content"]) for m in messages]
    assert texts[0] == ("user", None, "Compare <b>solar</b> and wind")
    assert ("user", None, "Germany") in texts and ("user", None, "Approved plan version 2") in texts
    titles = [t[1] for t in texts]
    assert "Plan v2 · 1 searches" in titles and "Searched the web · 2 queries" in titles
    assert any(t and t.startswith("Refused: plan is not approved") for t in titles)
    search = next(m for m in messages if m.get("metadata", {}).get("title", "").startswith("Searched"))
    assert "- b: failed" in search["content"] and "- a: ok" in search["content"]
    assert all(m.get("metadata", {}).get("title") != "ask_user" for m in messages)
    assert any("Two directions" in m["content"] and "1. Which one?" in m["content"] for m in messages)
    assert sum(1 for m in messages if m.get("options")) == 1  # only the open question has chips
    plan = next(m for m in messages if m.get("metadata", {}).get("title", "").startswith("Plan v2"))
    assert "Which is cheaper?" in plan["content"] and "- solar cost — get prices" in plan["content"]
    assert "`" not in plan["content"]
    assert messages[-3]["metadata"] == {"title": "Writing the report…", "status": "pending"}
    assert messages[-2]["content"] == "# Report"
    assert messages[-1]["metadata"]["title"] == "All sources found (1)" and "(MOCK)" in messages[-1]["content"]


def test_chat_messages_show_failure_and_continue_text():
    research, log = story()
    research.pending_question = None
    research.status = Status.cancelled
    research.status_message = "Cancelled by the user."
    messages = views.chat_messages(research, [line("user", "continue_with_assumptions", input={"detail": "x"})])
    assert messages[0]["content"] == "Use your best judgment"
    assert views.chat_messages(research, [])[-1]["content"] == "Cancelled by the user."


def test_pending_plan_approval_has_chip_but_not_the_plan_text():
    research = make_research()
    research.status = Status.waiting
    research.pending_question = Question(
        question_id="q1", kind=QuestionKind.plan_approval, context="Check", questions=["ok?"], choices=[]
    )
    last = views.chat_messages(research, [])[-1]
    assert "solar cost" not in last["content"] and last["options"]


def test_working_without_a_step_shows_thinking_in_chat_and_roadmap():
    research = make_research()
    assert views.chat_messages(research, [])[-1]["metadata"] == {"title": "Thinking…", "status": "pending"}
    assert "Thinking…" in roadmap.roadmap_html(research, [])
    research.status = Status.waiting
    assert views.chat_messages(research, []) == []


def test_answered_question_appears_in_chat():
    research, log = story()
    messages = views.chat_messages(research, log)
    answered = next(m for m in messages if "Which country?" in m["content"])
    assert "1. Where?" in answered["content"] and "options" not in answered
    assert messages.index(answered) < messages.index(next(m for m in messages if m["content"] == "Germany"))


def test_pending_question_options():
    research = make_research()
    research.pending_question = Question(
        question_id="q4", kind=QuestionKind.clarify, context="c", questions=["?"], choices=["x", "y"]
    )
    options = views.pending_question_message(research)["options"]
    assert [o["value"] for o in options] == ["q4|answer|x", "q4|answer|y", "q4|assume"]
    research.pending_question = Question(
        question_id="q5", kind=QuestionKind.plan_approval, context="c", questions=["?"], choices=[]
    )
    assert views.pending_question_message(research)["options"] == [{"label": "Approve plan", "value": "q5|approve"}]
    research.pending_question = Question(
        question_id="q6", kind=QuestionKind.clarify, context="c", questions=["?", "??"], choices=["x", "y"]
    )
    assert [o["value"] for o in views.pending_question_message(research)["options"]] == ["q6|assume"]


def test_roadmap_html_boxes_and_escaping():
    research, log = story()
    research.current_step = "Searching the web · 2 queries"
    html = roadmap.roadmap_html(research, log)
    labels = [
        ("plan_research", "v2"), ("ask_user", "clarify · q1"), ("ask_user", "plan approval · q2"),
        ("search_web", "2 queries · 1 ok"), ("you", "answered q1"), ("you", "approved v2"), ("you", "started"),
        ("ask_user", "direction · q3"),
    ]
    for name, rest in labels:
        assert f'<code>{name}</code><span class="rest"> · {rest}</span>' in html
    for piece in ('class="manager bad"', 'class="ask"', 'class="user"', "Searching the web · 2 queries…", "rmspin"):
        assert piece in html
    assert "<b>solar" not in html  # user text is escaped
    assert "&lt;b&gt;solar" in html


def test_parse_option():
    assert views_app().parse_option("q1|approve") == ("q1", "approve", "")
    assert views_app().parse_option("q2|answer|a|b") == ("q2", "answer", "a|b")
    assert views_app().parse_option("q3|assume") == ("q3", "assume", "")


def views_app():
    import app

    return app


def test_send_action():
    research = make_research()
    assert views_app().send_action(None) == "start"
    for status, expected in ((Status.done, "start"), (Status.failed, "start"), (Status.cancelled, "start"),
                             (Status.waiting, "answer"), (Status.working, "busy")):
        research.status = status
        assert views_app().send_action(research) == expected


def test_render_shows_chat_and_roadmap():
    app = views_app()
    research = app.store.create("hello")
    values = app.render(research.research_id)
    assert values[app.current_id] == research.research_id and "<" in values[app.roadmap_box]
    assert "value" not in values[app.message_box].constructor_args  # box is not cleared


def test_status_line():
    research = make_research()
    research.status = Status.waiting
    research.search_count = 5
    assert views.status_line(research) == "Waiting for your answer · 5 searches · limit 15"


def test_tick_skips_when_nothing_changed_and_renders_on_change():
    import gradio as gr

    app = views_app()
    research = app.store.create("tick")
    first = app.render(research.research_id)
    signature = first[app.signature_state]
    assert app.tick(research.research_id, signature) == gr.skip()
    research.current_step = "Writing the report"
    assert isinstance(app.tick(research.research_id, signature), dict)


def test_tick_never_sets_the_text_box_value():
    app = views_app()
    research = app.store.create("tick2")
    values = app.tick(research.research_id, ())
    assert "value" not in values[app.message_box].constructor_args


async def test_rejected_answer_warns_at_once_and_starts_nothing(monkeypatch):
    app = views_app()
    warnings = []
    monkeypatch.setattr(app.gr, "Warning", warnings.append)
    research = app.store.create("rejected")  # status working: nothing is waiting for an answer
    research.status = Status.waiting
    result = await app.send_message("hi", research.research_id, "q9")
    assert warnings and "q9" in warnings[0]
    assert not app.background_tasks
    from gradio import skip
    assert result == skip()

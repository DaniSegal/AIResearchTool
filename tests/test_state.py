import asyncio

import pytest

from contracts import Plan, Question, QuestionKind, SearchResult, SearchStatus, Source
from state import Answer, ResearchState, Status
from store import ResearchStore


def make_plan():
    return Plan(research_question="What is X?", topics=[], searches=[])


def make_finding(source_count):
    sources = [
        Source(source_id=f"S{n}", title="t", url="http://a", query="x")
        for n in range(1, source_count + 1)
    ]
    return SearchResult(query="x", status=SearchStatus.ok, summary="s", sources=sources)


def test_create_gives_working_state():
    research = ResearchStore().create("Study X")
    assert research.original_request == "Study X"
    assert research.updated_request == "Study X"
    assert research.status == Status.working


def test_ids_are_unique():
    store = ResearchStore()
    ids = {store.create("x").research_id for _ in range(50)}
    assert len(ids) == 50


def test_two_researches_stay_separate():
    store = ResearchStore()
    first = store.create("one")
    second = store.create("two")
    first.findings.append(make_finding(1))
    first.answers.append(Answer(question_id="q1", questions=["a?"], answer="b", action="answer"))
    first.status = Status.done
    assert second.findings == []
    assert second.answers == []
    assert second.status == Status.working
    assert len(store.all()) == 2


def test_get_unknown_id_raises_clear_error():
    with pytest.raises(KeyError, match="Unknown research id"):
        ResearchStore().get("r-nope")


def test_each_research_has_its_own_lock():
    store = ResearchStore()
    first = store.create("one")
    second = store.create("two")
    assert store.lock_for(first.research_id) is store.lock_for(first.research_id)
    assert store.lock_for(first.research_id) is not store.lock_for(second.research_id)


def test_lock_is_held_while_a_run_is_active():
    async def run():
        lock = store.lock_for(research_id)
        async with lock:
            return lock.locked()

    store = ResearchStore()
    research_id = store.create("one").research_id
    assert asyncio.run(run()) is True


def test_plan_approval():
    research = ResearchStore().create("x")
    assert research.is_plan_approved() is False
    research.plan = make_plan()
    research.plan_version = 1
    assert research.is_plan_approved() is False
    research.approved_plan_version = 1
    assert research.is_plan_approved() is True
    research.plan_version = 2  # plan changed after approval
    assert research.is_plan_approved() is False


def test_all_sources_flattens_findings():
    research = ResearchStore().create("x")
    research.findings = [make_finding(2), make_finding(1)]
    assert len(research.all_sources()) == 3
    assert research.next_source_id() == "S4"


def test_question_id_is_never_reused():
    research = ResearchStore().create("x")
    assert research.upcoming_question_id() == "q1"
    assert research.upcoming_question_id() == "q1"  # asking for it does not use it up
    research.count_question_asked()
    research.pending_question = None  # q1 dropped without an answer
    assert research.upcoming_question_id() == "q2"


def test_visible_step_shows_thinking_only_while_working():
    research = ResearchStore().create("x")
    assert research.visible_step() == "Thinking"
    research.current_step = "Writing the report"
    assert research.visible_step() == "Writing the report"
    research.status = Status.waiting
    assert research.visible_step() == ""


def test_history_accepts_arbitrary_dicts():
    research = ResearchStore().create("x")
    research.history.append({"role": "user", "content": "hi", "extra": [1, 2]})
    assert research.history[0]["extra"] == [1, 2]


def test_state_is_a_plain_model():
    assert isinstance(ResearchStore().create("x"), ResearchState)

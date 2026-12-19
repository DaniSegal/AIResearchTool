import json

import pytest

import citations
import evidence
from contracts import Report, SearchResult, SearchStatus, Source
from state import ResearchState
from tool_log import log_tool_call, log_user_action


def make_report(body="Fact [S2] and [S1] and [S2]."):
    return Report(short_summary="s", markdown_report=body, follow_up_questions=[],
                  assumptions=[], limitations=["small sample"], information_gaps=[])


def make_research():
    research = ResearchState(research_id="r1", original_request="req", updated_request="req")
    ok = SearchResult(query="q1", status=SearchStatus.ok, summary="s", sources=[
        Source(source_id="S1", title="MOCK one", url="https://example.com/1", query="q1"),
        Source(source_id="S2", title="Two", url="https://example.com/2", query="q1"),
    ])
    failed = SearchResult(query="q2", status=SearchStatus.failed, summary="", sources=[], error="timeout")
    empty = SearchResult(query="q3", status=SearchStatus.empty, summary="", sources=[])
    research.findings = [ok, failed, empty]
    return research


def test_cited_ids_in_order_of_first_appearance():
    assert citations.cited_ids("a [S2] b [S1] c [S2] [x]") == ["S2", "S1"]


def test_remove_unknown_citations():
    text, removed = citations.remove_unknown_citations("a [S1] b [S9]", ["S1"])
    assert text == "a [S1] b" and removed == ["S9"]


def test_grouped_citations_are_detected():
    assert citations.cited_ids("x [S1, S3] y [S2; S1]") == ["S1", "S3", "S2"]


def test_group_keeps_only_known_ids_in_normal_form():
    assert citations.remove_unknown_citations("x [S1, S9]", ["S1"]) == ("x [S1]", ["S9"])
    assert citations.remove_unknown_citations("x [S1, S3]", ["S1", "S3"])[0] == "x [S1][S3]"
    assert citations.remove_unknown_citations("x [S1; S2].", ["S1", "S2"])[0] == "x [S1][S2]."
    assert citations.remove_unknown_citations("x [S9, S8] y", ["S1"]) == ("x y", ["S9", "S8"])


def test_removing_a_citation_removes_the_space_before_it():
    assert citations.remove_unknown_citations("a [S9]. b", [])[0] == "a. b"
    assert citations.remove_unknown_citations("x [S9] y", [])[0] == "x y"


def test_markdown_link_escapes_title_and_wraps_url():
    link = citations.markdown_link("A [b] | c", "https://x.com/a(b)")
    assert link == "[A \\[b\\] \\| c](<https://x.com/a(b)>)"


def test_final_markdown_lists_only_cited_sources_and_gaps():
    markdown, removed = citations.final_markdown(make_research(), make_report("Fact [S2] and [S9]."))
    assert removed == ["S9"]
    assert "[S9]" not in markdown
    sources = markdown.split("## Sources")[1]
    assert '[S2] [Two](<https://example.com/2>) — from search "q1"' in sources and "[S1]" not in sources
    assert "## Assumptions\nNone stated." in markdown and "- small sample" in markdown
    assert 'Search "q2" failed: timeout' in markdown and 'Search "q3" returned no results' in markdown


def test_final_markdown_marks_mock_and_empty_gaps():
    research = make_research()
    research.findings = research.findings[:1]
    markdown, _ = citations.final_markdown(research, make_report("Fact [S1]."))
    assert "(MOCK)" in markdown and "## Information gaps\nNone found." in markdown


def test_export_run_writes_all_files(tmp_path, monkeypatch):
    research = make_research()
    research.report = make_report("# final report")
    log_user_action(research, "start", "req")
    log_tool_call(research, "ask_user", "why", {"kind": "clarify", "question_context": "ctx",
                                                "questions": ["which year?"], "choices": [],
                                                "question_id": "q1"}, "sent", True)
    log_user_action(research, "answer", "2024", "q1")
    for version, query in ((1, "first query"), (2, "second query")):
        research.plan_version = version
        plan = {"research_question": "rq", "topics": [], "searches": [{"query": query, "reason": "r"}]}
        log_tool_call(research, "plan_research", "why", {"plan": plan}, "{}", True)
    evidence.save_state(research)

    folder = evidence.export_run("r1", "general")
    assert (folder / "report.md").read_text(encoding="utf-8") == "# final report"
    assert json.loads((folder / "state.json").read_text(encoding="utf-8"))["research_id"] == "r1"
    assert len((folder / "tool_log.jsonl").read_text(encoding="utf-8").splitlines()) == 5
    transcript = (folder / "transcript.md").read_text(encoding="utf-8")
    assert "Original request: req" in transcript and "### Question q1 (clarify)" in transcript
    assert "**User (answer, q1):** 2024" in transcript
    assert transcript.index("Plan v1 queries") < transcript.index("Plan v2 queries")
    assert "first query" in transcript and "second query" in transcript and "Final status: working" in transcript


def test_export_run_without_report_or_log(tmp_path, monkeypatch):
    evidence.save_state(make_research())
    folder = evidence.export_run("r1", "bare")
    assert not (folder / "report.md").exists() and (folder / "transcript.md").exists()


def test_export_run_missing_state_gives_clear_error():
    with pytest.raises(FileNotFoundError, match="No saved state for nope in"):
        evidence.export_run("nope", "x")


def test_save_state_never_fails_a_run(caplog):
    research = make_research()
    research.history = [{"role": "user", "content": object()}]
    evidence.save_state(research)  # must not raise
    assert "Could not save state" in caplog.text


def test_transcript_marks_approved_plan():
    log_line = {"actor": "manager", "tool": "plan_research", "succeeded": True, "plan_version": 1,
                "input": {"plan": {"research_question": "rq", "topics": [], "searches": []}}}
    state = {"original_request": "r", "status": "done", "status_message": "", "search_count": 0,
             "question_rounds": 0, "plan_version": 2, "approved_plan_version": 1}
    assert "### Plan v1 (approved) queries" in evidence.transcript_text(state, [log_line])

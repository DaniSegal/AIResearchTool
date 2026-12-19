"""Shared fakes for the tests: plan, report and a fake manager helper."""

from contracts import Plan, PlannedSearch, Report

FAKE_PLAN = Plan(research_question="fake question", topics=["a"], searches=[PlannedSearch(query="q", reason="r")])
FAKE_REPORT = Report(
    short_summary="fake summary",
    markdown_report="## Findings\nA fact [S1] and a made-up one [S99].\n\n## Conclusions\nDone.",
    follow_up_questions=["next?"],
    assumptions=["fake assumption"],
    limitations=[],
    information_gaps=[],
)

"""Turn a ResearchState into text for the screen. No Gradio here."""

from contracts import QuestionKind, SearchStatus
from engine import progress_summary
from state import ResearchState, Status

STATUS_WORDS = {
    Status.working: "Working",
    Status.waiting: "Waiting for your answer",
    Status.done: "Done",
    Status.cancelled: "Cancelled",
    Status.failed: "Failed",
}

KIND_WORDS = {
    QuestionKind.clarify: "Clarifying question",
    QuestionKind.plan_approval: "Plan approval",
    QuestionKind.direction: "Choose a direction",
}


def status_text(research: ResearchState) -> str:
    lines = [f"**Status: {STATUS_WORDS[research.status]}**"]
    if research.status_message:
        lines.append(research.status_message)
    lines.append(progress_summary(research))
    return "\n\n".join(lines)


def question_text(research: ResearchState) -> str:
    question = research.pending_question
    if question is None:
        return ""
    lines = [f"**{question.question_id} · {KIND_WORDS[question.kind]}**", question.context]
    lines += [f"{number}. {text}" for number, text in enumerate(question.questions, start=1)]
    if question.choices:
        lines.append("Choices: " + ", ".join(question.choices))
    if question.kind == QuestionKind.plan_approval:
        lines.append(plan_text(research))  # the stored plan itself, not the manager's summary of it
    return "\n\n".join(lines)


def plan_text(research: ResearchState) -> str:
    plan = research.plan
    if plan is None:
        return ""
    approval = "approved" if research.is_plan_approved() else "not approved"
    lines = [
        f"**Plan version {research.plan_version} ({approval})**",
        f"Research question: {plan.research_question}",
        "Topics:",
    ]
    lines += [f"- {topic}" for topic in plan.topics]
    lines.append("Searches:")
    lines += [f"- `{search.query}`: {search.reason}" for search in plan.searches]
    return "\n".join(lines)


def count_findings(research: ResearchState, status: SearchStatus) -> int:
    return sum(1 for finding in research.findings if finding.status == status)


def sources_text(research: ResearchState) -> str:
    if not research.findings:
        return ""
    lines = [
        f"Searches: {count_findings(research, SearchStatus.ok)} ok, "
        f"{count_findings(research, SearchStatus.empty)} empty, "
        f"{count_findings(research, SearchStatus.failed)} failed."
    ]
    for finding in research.findings:
        lines.append(f"\n**{finding.query}**")
        if finding.status != SearchStatus.ok:
            lines.append(f"- {finding.status.value}: {finding.error}")
        for source in finding.sources:
            mock_mark = " (MOCK)" if source.title.startswith("MOCK") else ""
            lines.append(f"- [{source.source_id}] [{source.title}]({source.url}){mock_mark}")
    return "\n".join(lines)


def report_text(research: ResearchState) -> str:
    return research.report.markdown_report if research.report else ""


def research_label(research: ResearchState) -> str:
    return f"{research.research_id} · {research.original_request[:40]} · {research.status.value}"

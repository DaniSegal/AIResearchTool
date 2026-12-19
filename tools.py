"""The 4 tools of the manager agent. Each logs its call; refusals are returned as text."""

import asyncio
import json

from agents import RunContextWrapper, function_tool
from pydantic import ValidationError

import config
import planner
import searcher
import writer
from citations import final_markdown
from contracts import Question, QuestionKind, SearchResult, SearchStatus
from state import ResearchState, Status
from tool_log import log_tool_call

FINISHED_STATUSES = (Status.cancelled, Status.failed, Status.done)

# The point C rule. Used in the manager instructions AND in every search result,
# because the manager tends to forget it by the time it decides.
POINT_C_CHECK = (
    "Before write_report, ask a 'direction' question only if the user must choose: the results split into "
    "directions and the user's goal needs one focus they have not given, the scope is still unclear given "
    "what was found, or the user left a choice open for later. Do not ask if the request already says what "
    "to cover or compare, or if sources only disagree on facts (report the uncertainty instead)."
)


def refusal(research: ResearchState, needs_approved_plan: bool = False) -> str | None:
    if research.status in FINISHED_STATUSES:
        return f"REFUSED: the research is {research.status.value}."
    if research.pending_question:
        return f"REFUSED: waiting for the user's answer to {research.pending_question.question_id}."
    if needs_approved_plan and not research.is_plan_approved():
        return f"REFUSED: plan version {research.plan_version} is not approved by the user yet."
    return None


def finish(research: ResearchState, tool_name: str, reason: str, tool_input: dict, output: str) -> str:
    research.current_step = ""
    succeeded = not output.startswith(("REFUSED:", "ERROR:"))
    log_tool_call(research, tool_name, reason, tool_input, output, succeeded)
    return output


def answers_text(research: ResearchState) -> str:
    return "\n".join(
        f"Q: {' / '.join(answer.questions)}\nA: {answer.answer}" for answer in research.answers
    )


def build_planner_input(research: ResearchState, request: str, constraints: str) -> str:
    return (
        f"Original request: {research.original_request}\n"
        f"Updated request: {request}\n"
        f"Constraints: {constraints}\n"
        f"User answers:\n{answers_text(research)}"
    )


def build_writer_input(research: ResearchState) -> str:
    lines = [f"Research question: {research.plan.research_question}", f"User answers:\n{answers_text(research)}"]
    for finding in research.findings:
        if finding.status != SearchStatus.ok:
            lines.append(f"Search without results: {finding.query} ({finding.status.value}) {finding.error}".strip())
            continue
        sources = ", ".join(f"[{source.source_id}] {source.title}" for source in finding.sources)
        lines.append(f"Search: {finding.query}\nSummary: {finding.summary}\nSources: {sources}")
    for answer in research.answers:
        if answer.action == "continue_with_assumptions":
            lines.append(f"The user chose to continue with assumptions for: {' / '.join(answer.questions)}")
    return "\n\n".join(lines)


async def plan_research(
    research: ResearchState, reason: str, request_with_clarifications: str, constraints: str
) -> str:
    tool_input = {"request_with_clarifications": request_with_clarifications, "constraints": constraints}
    output = refusal(research)
    if not output:
        research.current_step = "Planning the research"
        try:
            plan = await planner.make_plan(build_planner_input(research, request_with_clarifications, constraints))
        except Exception as problem:
            return finish(research, "plan_research", reason, tool_input, f"ERROR: planner failed: {problem}")
        research.plan = plan
        research.plan_version += 1
        tool_input["plan"] = plan.model_dump()  # so the screen can show every version from the log
        research.updated_request = request_with_clarifications
        output = json.dumps(
            {"plan_version": research.plan_version, "approved": False, "plan": plan.model_dump()}
        )
    return finish(research, "plan_research", reason, tool_input, output)


def add_finding(research: ResearchState, result: SearchResult) -> None:
    # Sources are added back one by one so next_source_id() counts only numbered ones.
    numbered_sources = result.sources
    result.sources = []
    research.findings.append(result)
    for source in numbered_sources:
        source.source_id = research.next_source_id()
        result.sources.append(source)


def search_report(result: SearchResult) -> dict:
    return {
        "query": result.query,
        "status": result.status.value,
        "summary": result.summary,
        "sources": [source.model_dump(include={"source_id", "title", "url"}) for source in result.sources],
        "error": result.error,
    }


async def search_web(research: ResearchState, reason: str, queries: list[str]) -> str:
    output = refusal(research, needs_approved_plan=True)
    remaining = config.MAX_SEARCHES - research.search_count
    if not output and not queries:
        output = "ERROR: give at least one query."
    if not output and len(queries) > remaining:
        output = f"REFUSED: search limit reached; {remaining} searches remain."
    if not output:
        research.current_step = f"Searching the web · {len(queries)} queries"
        results = await asyncio.gather(*(searcher.run_search(query) for query in queries))
        for result in results:
            add_finding(research, result)
        research.search_count += len(queries)
        output = json.dumps({"results": [search_report(result) for result in results], "next_step": POINT_C_CHECK})
    return finish(research, "search_web", reason, {"queries": queries}, output)


async def write_report(research: ResearchState, reason: str) -> str:
    output = refusal(research, needs_approved_plan=True)
    has_good_findings = any(finding.status == SearchStatus.ok for finding in research.findings)
    if not output and not has_good_findings:
        output = "REFUSED: no successful search results to write from."
    if not output:
        research.current_step = "Writing the report"
        try:
            report = await writer.write_report(build_writer_input(research))
        except Exception as problem:
            return finish(research, "write_report", reason, {}, f"ERROR: writer failed: {problem}")
        markdown, removed = final_markdown(research, report)
        research.report = report.model_copy(update={"markdown_report": markdown})
        result = {"short_summary": report.short_summary, "follow_up_questions": report.follow_up_questions}
        if removed:
            result["removed_citations"] = removed
        output = json.dumps(result)
    return finish(research, "write_report", reason, {}, output)


def ask_user(
    research: ResearchState,
    reason: str,
    kind: QuestionKind,
    question_context: str,
    questions: list[str],
    choices: list[str],
) -> str:
    tool_input = {"kind": kind.value, "question_context": question_context, "questions": questions, "choices": choices}
    output = refusal(research)
    if not output and kind == QuestionKind.plan_approval and research.plan is None:
        output = "REFUSED: there is no plan to approve yet; call plan_research first."
    if not output and research.question_rounds >= config.MAX_QUESTION_ROUNDS:
        if research.is_plan_approved():
            output = "REFUSED: question limit reached; continue with stated assumptions or write the report."
        else:
            research.status = Status.failed
            research.status_message = "the question limit was reached before the plan was approved"
            output = "REFUSED: question limit reached before the plan was approved; the research ends."
    if not output:
        try:
            question = Question(
                question_id=research.upcoming_question_id(),
                kind=kind,
                context=question_context,
                questions=questions,
                choices=choices,
            )
        except ValidationError as problem:
            output = f"ERROR: {problem.errors()[0]['msg']}"
    if not output:
        research.count_question_asked()
        tool_input["question_id"] = question.question_id
        research.pending_question = question
        research.question_rounds += 1
        research.status = Status.waiting
        output = f"Question {question.question_id} sent to the user. Stop and wait for the answer."
    return finish(research, "ask_user", reason, tool_input, output)


@function_tool(name_override="plan_research")
async def plan_research_tool(
    run_context: RunContextWrapper[ResearchState], reason: str, request_with_clarifications: str, constraints: str
) -> str:
    """Make a new research plan (question, topics, searches). Use first, and again after the
    user's answers change the request. Returns the plan; the user must approve it before searching."""
    return await plan_research(run_context.context, reason, request_with_clarifications, constraints)


@function_tool(name_override="search_web")
async def search_web_tool(run_context: RunContextWrapper[ResearchState], reason: str, queries: list[str]) -> str:
    """Run web searches in parallel. Needs an approved plan. Returns, per query, a summary and
    sources (source_id, title, url). Failed searches still count toward the limit."""
    return await search_web(run_context.context, reason, queries)


@function_tool(name_override="write_report")
async def write_report_tool(run_context: RunContextWrapper[ResearchState], reason: str) -> str:
    """Write the final report from the successful searches. Needs an approved plan.
    Returns a short summary and follow-up questions."""
    return await write_report(run_context.context, reason)


@function_tool(name_override="ask_user")
def ask_user_tool(
    run_context: RunContextWrapper[ResearchState],
    reason: str,
    kind: QuestionKind,
    question_context: str,
    questions: list[str],
    choices: list[str],
) -> str:
    """Ask the user 1-3 questions and wait. Kinds: clarify, plan_approval (show the plan; the user
    approves with a button), direction. Stop after calling it; the answer arrives in a later run."""
    return ask_user(run_context.context, reason, kind, question_context, questions, choices)


MANAGER_TOOLS = [plan_research_tool, search_web_tool, write_report_tool, ask_user_tool]

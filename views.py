"""Turn a ResearchState into text for the screen. No Gradio here."""

import config
from citations import markdown_link
from contracts import QuestionKind
from state import ResearchState, Status

STATUS_WORDS = {
    Status.working: "Working",
    Status.waiting: "Waiting for your answer",
    Status.done: "Done",
    Status.cancelled: "Cancelled",
    Status.failed: "Failed",
}

def research_label(research: ResearchState) -> str:
    return f"{research.original_request[:40]} · {research.status.value}"


def status_line(research: ResearchState) -> str:
    return f"{STATUS_WORDS[research.status]} · {research.search_count} searches · limit {config.MAX_SEARCHES}"


# ---- chat timeline (Gradio Chatbot "messages" format) ----

USER_TEXTS = {"continue_with_assumptions": "Use your best judgment", "cancel": "Cancel"}


def short_reason(output: str) -> str:
    return output.split(":", 1)[-1].strip()[:80]


def manager_title(line: dict) -> str:
    tool = line["tool"]
    if not line["succeeded"]:
        word = "Refused" if line["output_summary"].startswith("REFUSED") else "Failed"
        return f"{word}: {short_reason(line['output_summary'])}"
    if tool == "plan_research":
        plan = line["input"].get("plan")
        searches = f" · {len(plan['searches'])} searches" if plan else ""
        return f"Plan v{line['plan_version']}{searches}"
    if tool == "search_web":
        return f"Searched the web · {len(line['input']['queries'])} queries"
    if tool == "write_report":
        return "Wrote the report"
    return tool


def plan_details(plan: dict) -> str:
    lines = [f"Research question: {plan['research_question']}", "Topics:"]
    lines += [f"- {topic}" for topic in plan["topics"]]
    lines.append("Searches:")
    lines += [f"- {search['query']} — {search['reason']}" for search in plan["searches"]]
    return "\n".join(lines)


def manager_details(research: ResearchState, line: dict) -> str:
    parts = [line["reason"]] if line["reason"] else []
    if line["tool"] == "search_web" and line["succeeded"]:
        statuses = {finding.query: finding.status.value for finding in research.findings}
        parts += [f"- {query}: {statuses.get(query, 'unknown')}" for query in line["input"]["queries"]]
    if line["tool"] == "plan_research" and line["input"].get("plan"):
        parts.append(plan_details(line["input"]["plan"]))
    return "\n\n".join(parts) or "No details."


def user_message_text(line: dict) -> str:
    return USER_TEXTS.get(line["tool"], line["input"]["detail"])


def question_lines(context: str, questions: list[str]) -> str:
    lines = [context] if context else []
    lines += [f"{number}. {text}" for number, text in enumerate(questions, start=1)]
    return "\n\n".join(lines) or "The manager has a question."


def answered_question_message(line: dict) -> dict:
    tool_input = line["input"]
    content = question_lines(tool_input.get("question_context", ""), tool_input.get("questions", []))
    return {"role": "assistant", "content": content}


def line_message(research: ResearchState, line: dict) -> dict:
    if line.get("actor") == "user":
        return {"role": "user", "content": user_message_text(line)}
    if line["tool"] == "ask_user" and line["succeeded"]:
        return answered_question_message(line)
    metadata = {"title": manager_title(line), "status": "done"}
    return {"role": "assistant", "content": manager_details(research, line), "metadata": metadata}


def question_options(question) -> list[dict]:
    if question.kind == QuestionKind.plan_approval:
        return [{"label": "Approve plan", "value": f"{question.question_id}|approve"}]
    options = []
    if len(question.questions) == 1:  # one click can only answer a single question
        options = [{"label": choice, "value": f"{question.question_id}|answer|{choice}"} for choice in question.choices]
    return options + [{"label": "Use your best judgment", "value": f"{question.question_id}|assume"}]


def pending_question_message(research: ResearchState) -> dict:
    question = research.pending_question
    content = question_lines(question.context, question.questions)
    return {"role": "assistant", "content": content, "options": question_options(question)}


def last_question_index(log_lines: list[dict]) -> int:
    asked = [i for i, line in enumerate(log_lines) if line["tool"] == "ask_user" and line["succeeded"]]
    return asked[-1] if asked else -1


def sources_message(research: ResearchState) -> dict:
    sources = research.all_sources()
    lines = [
        f"[{source.source_id}] {markdown_link(source.title, source.url)}" + (" (MOCK)" if source.is_mock() else "")
        for source in sources
    ]
    return {
        "role": "assistant",
        "content": "\n\n".join(lines) or "No sources.",
        "metadata": {"title": f"All sources found ({len(sources)})", "status": "done"},
    }


def chat_messages(research: ResearchState, log_lines: list[dict]) -> list[dict]:
    pending_index = last_question_index(log_lines) if research.pending_question else -1
    messages = []
    for index, line in enumerate(log_lines):
        # the still-open question is the last ask_user line; show it with its options instead
        message = pending_question_message(research) if index == pending_index else line_message(research, line)
        messages.append(message)
    if research.pending_question and pending_index == -1:
        messages.append(pending_question_message(research))
    if research.visible_step():
        messages.append(
            {"role": "assistant", "content": "", "metadata": {"title": research.visible_step() + "…", "status": "pending"}}
        )
    if research.report:
        messages.append({"role": "assistant", "content": research.report.markdown_report})
        messages.append(sources_message(research))
    if research.status in (Status.failed, Status.cancelled) and research.status_message:
        messages.append({"role": "assistant", "content": research.status_message})
    return messages

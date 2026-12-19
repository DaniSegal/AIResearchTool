"""Save and export the evidence of runs: final state, tool log, report and transcript."""

import json
import logging
import shutil
import sys
from pathlib import Path

from pydantic_core import PydanticSerializationError

import config
from state import ResearchState
from tool_log import log_path, read_tool_log


def state_path(research_id: str) -> Path:
    return Path(config.LOG_FOLDER) / f"{research_id}.state.json"


def save_state(research: ResearchState) -> None:
    try:  # saving evidence must never fail a run
        path = state_path(research.research_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(research.model_dump(mode="json"), indent=2), encoding="utf-8")
    except (OSError, PydanticSerializationError, TypeError, ValueError) as problem:
        logging.warning("Could not save state of %s: %s", research.research_id, problem)


def question_section(line: dict) -> str:
    tool_input = line["input"]
    parts = [f"### Question {tool_input.get('question_id', '?')} ({tool_input['kind']})"]
    if tool_input.get("question_context"):
        parts.append(f"Context: {tool_input['question_context']}")
    parts += [f"{number}. {text}" for number, text in enumerate(tool_input["questions"], start=1)]
    return "\n".join(parts)


def user_section(line: dict) -> str:
    question_id = line["input"].get("question_id", "")
    label = f"User ({line['tool']}{', ' + question_id if question_id else ''})"
    return f"**{label}:** {line['input']['detail']}"


def plan_section(plan: dict, version: int, approved: bool) -> str:
    queries = "\n".join(f"- {search['query']}" for search in plan["searches"])
    return f"### Plan v{version}{' (approved)' if approved else ''} queries\nResearch question: {plan['research_question']}\n{queries}"


def conversation_parts(log_lines: list[dict], approved_version: int) -> list[str]:
    parts = []
    for line in log_lines:
        if line["actor"] == "user":
            parts.append(user_section(line))
        elif line["tool"] == "ask_user" and line["succeeded"]:
            parts.append(question_section(line))
        elif line["tool"] == "plan_research" and line["succeeded"]:
            parts.append(plan_section(line["input"]["plan"], line["plan_version"], line["plan_version"] == approved_version))
    return parts


def transcript_text(state: dict, log_lines: list[dict]) -> str:
    header = [
        "# Transcript",
        f"Original request: {state['original_request']}",
        "## Conversation",
    ]
    footer = [
        "## Result",
        f"Final status: {state['status']}",
        f"Status message: {state['status_message'] or '-'}",
        f"Searches: {state['search_count']} · question rounds: {state['question_rounds']} · "
        f"plan versions: {state['plan_version']} (approved: {state['approved_plan_version']})",
    ]
    return "\n\n".join(header + conversation_parts(log_lines, state["approved_plan_version"]) + footer) + "\n"


def export_run(research_id: str, name: str) -> Path:
    if not state_path(research_id).exists():
        raise FileNotFoundError(f"No saved state for {research_id} in {config.LOG_FOLDER}")
    state = json.loads(state_path(research_id).read_text(encoding="utf-8"))
    log_lines = read_tool_log(research_id)
    folder = Path(config.RESULTS_FOLDER) / name
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(state_path(research_id), folder / "state.json")
    if log_path(research_id).exists():
        shutil.copyfile(log_path(research_id), folder / "tool_log.jsonl")
    if state["report"]:
        (folder / "report.md").write_text(state["report"]["markdown_report"], encoding="utf-8")
    (folder / "transcript.md").write_text(transcript_text(state, log_lines), encoding="utf-8")
    return folder


def saved_runs() -> list[str]:
    """One line per saved research, newest first: id, status and the start of the request."""
    paths = sorted(Path(config.LOG_FOLDER).glob("*.state.json"), key=lambda path: path.stat().st_mtime, reverse=True)
    lines = []
    for path in paths:
        state = json.loads(path.read_text(encoding="utf-8"))
        lines.append(f"{state['research_id']}  {state['status']:<9}  {state['original_request'][:60]}")
    return lines


if __name__ == "__main__":
    if len(sys.argv) == 1:
        print("\n".join(saved_runs()) or "No saved runs yet.")
        sys.exit("Usage: python evidence.py <research_id> <name>")
    if len(sys.argv) != 3:
        sys.exit("Usage: python evidence.py <research_id> <name>")
    try:
        print(f"Exported to {export_run(sys.argv[1], sys.argv[2])}")
    except FileNotFoundError as problem:
        sys.exit(str(problem))

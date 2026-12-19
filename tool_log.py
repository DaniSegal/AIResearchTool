"""Tool call log: one JSON line per call, one file per research."""

import json
from datetime import datetime
from pathlib import Path

import config
from state import ResearchState


def log_path(research_id: str) -> Path:
    return Path(config.LOG_FOLDER) / f"{research_id}.jsonl"


def log_tool_call(
    research: ResearchState,
    tool_name: str,
    reason: str,
    tool_input: dict,
    output_summary: str,
    succeeded: bool,
) -> None:
    line = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "tool": tool_name,
        "reason": reason,
        "input": tool_input,
        "output_summary": output_summary[:200],
        "succeeded": succeeded,
        "status": research.status.value,
        "search_count": research.search_count,
        "question_rounds": research.question_rounds,
        "plan_version": research.plan_version,
        "approved_plan_version": research.approved_plan_version,
    }
    path = log_path(research.research_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(line) + "\n")


def read_tool_log(research_id: str) -> list[dict]:
    path = log_path(research_id)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

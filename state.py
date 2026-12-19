"""The state of one research. The single source of truth."""

from enum import Enum

from pydantic import BaseModel

from contracts import Plan, Question, Report, SearchResult, Source


class Status(str, Enum):
    working = "working"
    waiting = "waiting"
    done = "done"
    cancelled = "cancelled"
    failed = "failed"


class Answer(BaseModel):
    question_id: str
    questions: list[str]
    answer: str
    action: str  # "answer", "approve_plan" or "continue_with_assumptions"


class ResearchState(BaseModel):
    research_id: str
    original_request: str
    updated_request: str
    answers: list[Answer] = []
    plan: Plan | None = None
    plan_version: int = 0
    approved_plan_version: int = 0  # 0 = nothing approved
    findings: list[SearchResult] = []
    pending_question: Question | None = None
    report: Report | None = None
    search_count: int = 0
    question_rounds: int = 0
    questions_asked: int = 0  # only goes up, so a question id is never reused
    history: list[dict] = []  # the SDK conversation input list
    status: Status = Status.working
    status_message: str = ""
    current_step: str = ""  # what the manager is doing right now, for the screen

    def is_plan_approved(self) -> bool:
        return self.plan is not None and self.approved_plan_version == self.plan_version

    def all_sources(self) -> list[Source]:
        return [source for finding in self.findings for source in finding.sources]

    def upcoming_question_id(self) -> str:
        return f"q{self.questions_asked + 1}"

    def count_question_asked(self) -> None:  # called only after the question is valid
        self.questions_asked += 1

    def visible_step(self) -> str:
        if self.status != Status.working:
            return ""
        return self.current_step or "Thinking"

    def next_source_id(self) -> str:
        return f"S{len(self.all_sources()) + 1}"

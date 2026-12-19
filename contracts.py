"""Data shapes for tool inputs and outputs."""

from enum import Enum

from pydantic import BaseModel, Field, field_validator

import config


class PlannedSearch(BaseModel):  # Lab 4 WebSearchItem
    query: str = Field(description="The web search query to run.")
    reason: str = Field(description="Why this search helps answer the question.")


class Plan(BaseModel):  # Lab 4 WebSearchPlan, extended with the research question and topics
    research_question: str = Field(description="The updated research question.")
    topics: list[str] = Field(description="Main topics the research will cover.")
    searches: list[PlannedSearch] = Field(description="Searches to run.")


MOCK_TITLE_PREFIX = "MOCK"  # titles made by the mock search start with this


class Source(BaseModel):
    source_id: str  # like "S1"
    title: str
    url: str
    query: str  # the search query it came from

    def is_mock(self) -> bool:
        return self.title.startswith(MOCK_TITLE_PREFIX)


class SearchStatus(str, Enum):
    ok = "ok"
    empty = "empty"
    failed = "failed"


class SearchResult(BaseModel):
    query: str
    status: SearchStatus
    summary: str
    sources: list[Source]
    error: str = ""


class Report(BaseModel):  # Lab 4 ReportData, extended with assumptions, limitations and gaps
    short_summary: str = Field(description="A 2-3 sentence summary of the findings.")
    markdown_report: str = Field(description="The full report in markdown.")
    follow_up_questions: list[str] = Field(description="Topics to research next.")
    assumptions: list[str] = Field(description="Assumptions made, one short sentence each.")
    limitations: list[str] = Field(description="Limits of the research, one short sentence each.")
    information_gaps: list[str] = Field(description="What could not be found or confirmed.")


class QuestionKind(str, Enum):
    clarify = "clarify"
    plan_approval = "plan_approval"
    direction = "direction"


class Question(BaseModel):
    question_id: str  # like "q1"
    kind: QuestionKind
    context: str  # short reason for asking
    questions: list[str]
    choices: list[str] = []

    @field_validator("questions")
    @classmethod
    def check_questions(cls, questions: list[str]) -> list[str]:
        if not 1 <= len(questions) <= config.MAX_QUESTIONS_PER_ROUND:
            raise ValueError(f"Ask 1 to {config.MAX_QUESTIONS_PER_ROUND} questions.")
        if any(not question.strip() for question in questions):
            raise ValueError("Questions must not be empty.")
        return questions

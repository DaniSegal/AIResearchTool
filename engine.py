"""The only place the manager runs. Plumbing only: the manager decides the research order."""

from agents import Runner
from agents.exceptions import MaxTurnsExceeded

import config
from contracts import QuestionKind
from manager import manager_agent
from state import Answer, ResearchState, Status
from store import ResearchStore

FINISHED_STATUSES = (Status.done, Status.failed, Status.cancelled)


class RejectedAction(Exception):
    """A user action that is refused. The message is shown to the user."""


async def run_manager(research: ResearchState) -> list[dict]:
    result = await Runner.run(
        manager_agent, research.history, context=research, max_turns=config.MAX_MANAGER_TURNS
    )
    return result.to_input_list()


def progress_summary(research: ResearchState) -> str:
    if research.plan is None:
        plan_text = "no plan yet"
    else:
        approval = "approved" if research.is_plan_approved() else "not approved"
        plan_text = f"plan version {research.plan_version} ({approval})"
    return (
        f"So far: {plan_text}, {research.search_count} of {config.MAX_SEARCHES} searches used, "
        f"{len(research.all_sources())} sources found, report: {'yes' if research.report else 'no'}."
    )


class ResearchEngine:
    def __init__(self, store: ResearchStore):
        self.store = store

    def create(self, request: str) -> ResearchState:
        if not request.strip():
            raise RejectedAction("Write what you want to research.")
        research = self.store.create(request)
        research.history = [{"role": "user", "content": request}]
        research.status = Status.working
        return research

    async def run_new(self, research_id: str) -> ResearchState:
        return await self._run(self.store.get(research_id))

    async def answer(self, research_id: str, question_id: str, text: str) -> ResearchState:
        if not text.strip():
            raise RejectedAction("Write an answer first.")
        research = self._open_question(research_id, question_id)
        message = f"Answer to {question_id}: {text}"
        return await self._resume(research, text, message)

    async def approve_plan(self, research_id: str, question_id: str) -> ResearchState:
        research = self._open_question(research_id, question_id)
        if research.pending_question.kind != QuestionKind.plan_approval:
            raise RejectedAction(f"{question_id} is not a plan approval.")
        version = research.plan_version
        research.approved_plan_version = version
        message = f"The user approved plan version {version}."
        return await self._resume(research, f"Approved plan version {version}", message)

    async def continue_with_assumptions(self, research_id: str, question_id: str) -> ResearchState:
        research = self._open_question(research_id, question_id)
        if research.pending_question.kind == QuestionKind.plan_approval:
            raise RejectedAction("A plan cannot be approved by assumption. Approve or change it.")
        message = (
            f"Continue with clearly stated assumptions for the open questions ({question_id}). "
            "Write the assumptions into the constraints of the plan."
        )
        return await self._resume(research, "Continue with explicit assumptions", message)

    def cancel(self, research_id: str) -> ResearchState:
        research = self.store.get(research_id)
        if research.status in FINISHED_STATUSES:
            raise RejectedAction(f"This research is already {research.status.value}.")
        research.status = Status.cancelled
        research.pending_question = None
        research.status_message = "Cancelled by the user."
        return research

    def _open_question(self, research_id: str, question_id: str) -> ResearchState:
        if self.store.lock_for(research_id).locked():
            raise RejectedAction("This research is already running.")
        research = self.store.get(research_id)
        question = research.pending_question
        if research.status != Status.waiting or question is None:
            raise RejectedAction(f"{question_id} is already answered.")
        if question.question_id != question_id:
            raise RejectedAction(f"{question_id} is not the open question.")
        return research

    async def _resume(self, research: ResearchState, answer_text: str, message: str) -> ResearchState:
        # No await before this state change, so a double click cannot pass twice.
        question = research.pending_question
        research.answers.append(
            Answer(question_id=question.question_id, questions=question.questions, answer=answer_text)
        )
        research.pending_question = None
        research.status = Status.working
        research.history = research.history + [{"role": "user", "content": message}]
        return await self._run(research)

    async def _run(self, research: ResearchState) -> ResearchState:
        lock = self.store.lock_for(research.research_id)
        if lock.locked():
            raise RejectedAction("This research is already running.")
        async with lock:
            research.status = Status.working
            try:
                research.history = await run_manager(research)
                self._settle_status(research)
            except MaxTurnsExceeded:
                self._fail(research, "the manager used up its steps")
            except Exception as problem:
                self._fail(research, f"{type(problem).__name__}: {problem}")
        return research

    def _settle_status(self, research: ResearchState) -> None:
        if research.status == Status.cancelled:
            return
        if research.status == Status.failed:  # a tool ended the research
            self._fail(research, research.status_message)
        elif research.pending_question:
            research.status = Status.waiting
        elif research.report:
            research.status = Status.done
        else:
            self._fail(research, "the manager stopped without a report or a question")

    def _fail(self, research: ResearchState, reason: str) -> None:
        research.status = Status.failed
        research.status_message = f"Research failed: {reason}. {progress_summary(research)}"

"""The only place the manager runs. Plumbing only: the manager decides the research order."""

import asyncio

from agents import Runner
from agents.exceptions import MaxTurnsExceeded

import config
from contracts import QuestionKind
from evidence import save_state
from manager import manager_agent
from state import Answer, ResearchState, Status
from store import ResearchStore
from tool_log import log_user_action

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
        f"So far: {plan_text}, {research.search_count} searches (limit {config.MAX_SEARCHES}), "
        f"{len(research.all_sources())} sources found, report: {'yes' if research.report else 'no'}."
    )


def manager_reply(history: list[dict]) -> str:
    """The text of the manager's last message, if its last turn was text and not a tool call."""
    last = history[-1] if history else {}
    if last.get("role") != "assistant":
        return ""
    content = last.get("content", "")
    if isinstance(content, str):
        return content.strip()
    return " ".join(part.get("text", "") for part in content if isinstance(part, dict)).strip()


class ResearchEngine:
    def __init__(self, store: ResearchStore):
        self.store = store
        self.tasks: dict[str, asyncio.Task] = {}  # the running manager call of each research

    def create(self, request: str) -> ResearchState:
        if not request.strip():
            raise RejectedAction("Write what you want to research.")
        research = self.store.create(request)
        research.history = [{"role": "user", "content": request}]
        research.status = Status.working
        log_user_action(research, "start", request)
        return research

    async def run(self, research_id: str) -> ResearchState:
        return await self._run(self.store.get(research_id))

    # answer, approve_plan and continue_with_assumptions only accept the action (sync, so a
    # refusal shows at once). The screen then awaits run().
    def answer(self, research_id: str, question_id: str, text: str) -> ResearchState:
        if not text.strip():
            raise RejectedAction("Write an answer first.")
        research = self._open_question(research_id, question_id)
        message = f"Answer to {question_id}: {text}"
        return self._resume(research, "answer", text, message)

    def approve_plan(self, research_id: str, question_id: str) -> ResearchState:
        research = self._open_question(research_id, question_id)
        if research.pending_question.kind != QuestionKind.plan_approval:
            raise RejectedAction(f"{question_id} is not a plan approval.")
        version = research.plan_version
        research.approved_plan_version = version
        message = f"The user approved plan version {version}."
        return self._resume(research, "approve_plan", f"Approved plan version {version}", message)

    def continue_with_assumptions(self, research_id: str, question_id: str) -> ResearchState:
        research = self._open_question(research_id, question_id)
        if research.pending_question.kind == QuestionKind.plan_approval:
            raise RejectedAction("A plan cannot be approved by assumption. Approve or change it.")
        message = (
            f"Continue with clearly stated assumptions for the open questions ({question_id}). "
            "Write the assumptions into the constraints of the plan."
        )
        return self._resume(research, "continue_with_assumptions", "Continue with explicit assumptions", message)

    def cancel(self, research_id: str) -> ResearchState:
        research = self.store.get(research_id)
        if research.status in FINISHED_STATUSES:
            raise RejectedAction(f"This research is already {research.status.value}.")
        research.status = Status.cancelled
        research.pending_question = None
        research.status_message = "Cancelled by the user."
        log_user_action(research, "cancel", "Cancelled by the user.")
        task = self.tasks.get(research_id)
        if task:
            task.cancel()
        save_state(research)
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

    def _resume(self, research: ResearchState, action: str, answer_text: str, message: str) -> ResearchState:
        # No await before this state change, so a double click cannot pass twice.
        question = research.pending_question
        research.answers.append(
            Answer(question_id=question.question_id, questions=question.questions, answer=answer_text, action=action)
        )
        research.pending_question = None
        research.status = Status.working
        log_user_action(research, action, answer_text, question.question_id)
        research.history = research.history + [{"role": "user", "content": message}]
        return research

    async def _run(self, research: ResearchState) -> ResearchState:
        lock = self.store.lock_for(research.research_id)
        if lock.locked():
            raise RejectedAction("This research is already running.")
        if research.status == Status.cancelled:  # stopped before the task started
            return research
        async with lock:
            self.tasks[research.research_id] = asyncio.current_task()
            try:
                research.history = await run_manager(research)
                self._settle_status(research)
            except asyncio.CancelledError:
                if research.status != Status.cancelled:  # not our stop button: let it go up
                    raise
            except MaxTurnsExceeded:
                self._fail(research, "the manager used up its steps")
            except Exception as problem:
                self._fail(research, f"{type(problem).__name__}: {problem}")
            finally:
                research.current_step = ""
                self.tasks.pop(research.research_id, None)
                save_state(research)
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
        elif reply := manager_reply(research.history):  # show the manager's own words, not a generic error
            research.status = Status.failed
            research.status_message = f"{reply}\n\nThis research ended without a report. {progress_summary(research)}"
        else:
            self._fail(research, "the manager stopped without a report or a question")

    def _fail(self, research: ResearchState, reason: str) -> None:
        research.status = Status.failed
        research.status_message = f"Research failed: {reason}. {progress_summary(research)}"

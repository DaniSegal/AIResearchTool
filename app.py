"""The Gradio screen. Wiring only: the engine decides, views.py writes the text."""

import gradio as gr

import views
from contracts import QuestionKind
from engine import RejectedAction, ResearchEngine
from store import ResearchStore
from tool_log import read_tool_log

store = ResearchStore()
engine = ResearchEngine(store)


def picker_choices() -> list[tuple[str, str]]:
    return [(views.research_label(research), research.research_id) for research in store.all()]


def render(research_id: str):
    """One value per output component, in the same order as `outputs` below."""
    research = store.get(research_id) if research_id else None
    if research is None:
        return empty_render()
    question = research.pending_question
    has_choices = bool(question and question.choices)
    is_plan_approval = bool(question and question.kind == QuestionKind.plan_approval)
    waiting = question is not None
    return (
        research_id,
        question.question_id if question else "",
        gr.Dropdown(choices=picker_choices(), value=research_id),
        views.status_text(research),
        views.question_text(research),
        gr.Radio(choices=question.choices if has_choices else [], value=None, visible=has_choices),
        gr.Textbox(value="", visible=waiting),
        gr.Button(visible=waiting),
        gr.Button(visible=is_plan_approval),
        gr.Button(visible=waiting and not is_plan_approval),
        gr.Button(visible=research.status.value in ("working", "waiting")),
        views.plan_text(research),
        views.sources_text(research),
        views.report_text(research),
        read_tool_log(research_id),
    )


def empty_render():
    return (
        "",
        "",
        gr.Dropdown(choices=picker_choices(), value=None),
        "",
        "",
        gr.Radio(choices=[], visible=False),
        gr.Textbox(value="", visible=False),
        gr.Button(visible=False),
        gr.Button(visible=False),
        gr.Button(visible=False),
        gr.Button(visible=False),
        "",
        "",
        "",
        [],
    )


def working_render():
    """Only the status changes while the engine works."""
    return (gr.skip(), gr.skip(), gr.skip(), "**Status: Working...**") + (gr.skip(),) * 11


def join_answer(choice: str | None, typed_text: str) -> str:
    return " - ".join(part.strip() for part in (choice, typed_text) if part and part.strip())


async def start_research(request: str):
    try:
        research = engine.create(request)
    except RejectedAction as error:
        gr.Warning(str(error))
        yield empty_render()
        return
    yield render(research.research_id)  # shows Working and the Cancel button
    await engine.run_new(research.research_id)
    yield render(research.research_id)


async def run_action(research_id: str, action):
    """Run one engine action on the open question, then show the new state."""
    yield working_render()
    try:
        await action()
    except RejectedAction as error:
        gr.Warning(str(error))
    yield render(research_id)


async def send_answer(research_id: str, question_id: str, choice: str | None, typed_text: str):
    answer = join_answer(choice, typed_text)
    async for values in run_action(research_id, lambda: engine.answer(research_id, question_id, answer)):
        yield values


async def approve_plan(research_id: str, question_id: str):
    async for values in run_action(research_id, lambda: engine.approve_plan(research_id, question_id)):
        yield values


async def continue_with_assumptions(research_id: str, question_id: str):
    async for values in run_action(
        research_id, lambda: engine.continue_with_assumptions(research_id, question_id)
    ):
        yield values


def cancel_research(research_id: str):
    try:
        engine.cancel(research_id)
    except RejectedAction as error:
        gr.Warning(str(error))
    return render(research_id)


def switch_research(research_id: str):
    return render(research_id)


def load_picker():
    return gr.Dropdown(choices=picker_choices())


with gr.Blocks(title="AIResearchTool") as ui:
    gr.Markdown("# AIResearchTool")
    current_id = gr.State("")
    shown_question_id = gr.State("")  # the question on screen, so a late double click is rejected

    with gr.Row():
        request_box = gr.Textbox(label="Research request", scale=4)
        start_button = gr.Button("Start research", variant="primary", scale=1)

    picker = gr.Dropdown(label="Researches", choices=[], interactive=True)
    status_box = gr.Markdown()

    question_box = gr.Markdown()
    choices_radio = gr.Radio(label="Choices", choices=[], visible=False)
    answer_box = gr.Textbox(label="Your answer", visible=False)
    with gr.Row():
        send_button = gr.Button("Send answer", visible=False)
        approve_button = gr.Button("Approve plan", visible=False)
        assume_button = gr.Button("Continue with assumptions", visible=False)
        cancel_button = gr.Button("Cancel research", visible=False)

    with gr.Tab("Plan"):
        plan_box = gr.Markdown()
    with gr.Tab("Sources"):
        sources_box = gr.Markdown()
    with gr.Tab("Report"):
        report_box = gr.Markdown()
    with gr.Tab("Tool log"):
        log_box = gr.JSON()

    outputs = [
        current_id, shown_question_id, picker, status_box, question_box, choices_radio, answer_box,
        send_button, approve_button, assume_button, cancel_button,
        plan_box, sources_box, report_box, log_box,
    ]  # fmt: skip

    start_button.click(start_research, inputs=request_box, outputs=outputs)
    send_button.click(send_answer, inputs=[current_id, shown_question_id, choices_radio, answer_box], outputs=outputs)
    approve_button.click(approve_plan, inputs=[current_id, shown_question_id], outputs=outputs)
    assume_button.click(continue_with_assumptions, inputs=[current_id, shown_question_id], outputs=outputs)
    cancel_button.click(cancel_research, inputs=current_id, outputs=outputs)
    picker.input(switch_research, inputs=picker, outputs=outputs)
    ui.load(load_picker, outputs=picker)

ui.queue(default_concurrency_limit=None)  # two tabs must not wait for each other


if __name__ == "__main__":
    ui.launch()

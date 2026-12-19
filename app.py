"""The Gradio screen. Wiring only: the engine decides, views.py writes the text."""

import asyncio
import logging

import gradio as gr

import roadmap
import views
from engine import RejectedAction, ResearchEngine
from state import Status
from store import ResearchStore
from tool_log import read_tool_log

store = ResearchStore()
engine = ResearchEngine(store)

ASK_PLACEHOLDER = "What do you want to research?"
PLACEHOLDERS = {
    "plan_approval": "Suggest a change, or approve above",
    "answer": "Type your answer",
    "busy": "Working…",
}
THEME = gr.themes.Soft(neutral_hue="slate", radius_size="lg")
# Look: close to ChatGPT. Calm chat, your messages as bubbles, pill buttons, clear borders.
CSS = """
.gradio-container { font-family: system-ui, -apple-system, "Segoe UI", sans-serif; }
:root, .dark { --border-color-primary: rgba(148, 163, 184, 0.3); --line: rgba(148, 163, 184, 0.35); }
#center { max-width: 800px; margin: 0 auto; padding-top: 8px; }

#chat, #chat .wrapper, #chat .panel-wrap, #chat .message-row, #chat .bot.message {
  background: transparent !important; border: none !important; box-shadow: none !important; }
#chat .top-panel, #chat .message-buttons { display: none !important; }
#chat .prose { font-size: 16px; line-height: 1.7; }
#chat .user-row { justify-content: flex-end; }
#chat .user.message { margin-left: auto; width: fit-content; max-width: 75%; border-radius: 22px !important;
  background: rgba(148, 163, 184, 0.16) !important; padding: 10px 18px; }
#chat .thought-group { border: 1px solid var(--line) !important; border-radius: 12px !important; }
#chat .thought-group .title, #chat .thought-group .title * { font-size: 14px !important; }
#chat .options { display: flex !important; gap: 8px; justify-content: flex-start !important; flex-wrap: wrap;
  margin-left: 0 !important; padding-left: 0 !important; }
#chat .options .option { width: auto !important; }
#chat * { scrollbar-width: thin; scrollbar-color: rgba(148, 163, 184, 0.3) transparent; }
#chat button.option { border-radius: 999px !important; border: 1px solid var(--line) !important;
  background: transparent !important; padding: 7px 16px !important; font-size: 14px; transition: background 0.15s; }
#chat button.option:hover { background: rgba(148, 163, 184, 0.14) !important; border-color: rgba(148, 163, 184, 0.6) !important; }

#composer-row { align-items: center; gap: 8px; margin-top: 4px; }
#composer textarea { border-radius: 26px !important; padding: 13px 20px !important; font-size: 15.5px;
  border: 1px solid var(--line) !important; background: rgba(148, 163, 184, 0.08) !important; }
#send-button { border-radius: 50% !important; width: 46px; height: 46px; min-width: 46px !important;
  padding: 0 !important; font-size: 19px; flex: 0 0 46px; }
#stop-button { border-radius: 999px !important; flex: 0 0 auto; border: 1px solid var(--line) !important; }

#new-button { border-radius: 999px !important; border: 1px solid var(--line) !important;
  background: transparent !important; font-weight: 500; }
#new-button:hover { background: rgba(148, 163, 184, 0.12) !important; }
.form:has(#research-list), #research-list, #research-list * { box-shadow: none !important; }
.form:has(#research-list) { background: transparent !important; border: none !important; }
#research-list, #research-list .wrap { background: transparent !important; border: none !important; gap: 2px;
  padding: 0 !important; }
#research-list input[type=radio] { display: none; }
#research-list label { background: transparent !important; border: none !important; border-radius: 10px !important;
  padding: 9px 12px !important; font-size: 14px; width: 100%; }
#research-list label:hover { background: rgba(148, 163, 184, 0.1) !important; }
#research-list label.selected { background: rgba(148, 163, 184, 0.18) !important; color: inherit !important; }
"""
TICK_SECONDS = 0.8

background_tasks: set[asyncio.Task] = set()  # strong references, or a task can be garbage collected


# ---- pure helpers ----

def parse_option(value: str) -> tuple[str, str, str]:
    """'q1|answer|Germany' -> ('q1', 'answer', 'Germany'). The text may contain '|'."""
    question_id, action, *rest = value.split("|", 2)
    return question_id, action, "|".join(rest)


def send_action(research) -> str:
    if research is None or research.status in (Status.done, Status.failed, Status.cancelled):
        return "start"
    return "answer" if research.status == Status.waiting else "busy"


def placeholder_for(research) -> str:
    action = send_action(research)
    if action == "start":
        return ASK_PLACEHOLDER
    if action == "busy":
        return PLACEHOLDERS["busy"]
    question = research.pending_question
    return PLACEHOLDERS["plan_approval" if question and question.kind.value == "plan_approval" else "answer"]


def list_choices() -> list[tuple[str, str]]:
    return [(views.research_label(research), research.research_id) for research in reversed(store.all())]


def make_signature(research_id: str, research, log: list[dict]) -> tuple:
    """Changes whenever the screen would look different. The timer re-renders only then."""
    if research is None:
        return (research_id, len(store.all()))
    question = research.pending_question
    return (
        research_id, research.status.value, len(log), research.current_step,
        question.question_id if question else "", research.search_count, len(store.all()),
    )  # fmt: skip


# ---- one render for the screen ----

def render(research_id: str, clear_box: bool = False, log: list[dict] | None = None) -> dict:
    """A value for each component that changes. Never sets the text box value unless clear_box."""
    research = store.get(research_id) if research_id else None
    log = log if log is not None else (read_tool_log(research_id) if research else [])
    box = gr.Textbox(placeholder=placeholder_for(research), **({"value": ""} if clear_box else {}))
    values = {
        current_id: research_id if research else "",
        shown_question_id: research.pending_question.question_id if research and research.pending_question else "",
        signature_state: make_signature(research_id if research else "", research, log),
        research_list: gr.Radio(choices=list_choices(), value=research_id if research else None),
        message_box: box,
        stop_button: gr.Button(visible=research is not None and research.status == Status.working),
    }
    if research is None:
        return {**values, chat: [], roadmap_box: "", log_box: []}
    return {
        **values,
        chat: views.chat_messages(research, log),
        roadmap_box: roadmap.roadmap_html(research, log),
        log_box: log,
    }


# ---- handlers ----

def start_background(coroutine) -> None:
    task = asyncio.create_task(coroutine)
    background_tasks.add(task)
    task.add_done_callback(finish_background)


def finish_background(task: asyncio.Task) -> None:
    background_tasks.discard(task)
    if not task.cancelled() and task.exception():
        logging.error("Research run failed", exc_info=task.exception())


def tick(research_id: str, old_signature: tuple):
    research = store.get(research_id) if research_id else None
    log = read_tool_log(research_id) if research else []
    if make_signature(research_id, research, log) == old_signature:
        return gr.skip()
    return render(research_id, log=log)


async def accept_and_run(research_id: str, accept, clear_box: bool = False):
    """`accept` is a sync engine call. A refusal shows at once; otherwise the run goes to the background."""
    try:
        accept()
    except RejectedAction as error:
        gr.Warning(str(error))
        return gr.skip()
    start_background(engine.run(research_id))
    return render(research_id, clear_box)


async def send_message(text: str, research_id: str, question_id: str):
    if not text or not text.strip():
        gr.Warning("Type a message first.")
        return gr.skip()
    research = store.get(research_id) if research_id else None
    action = send_action(research)
    if action == "busy":
        gr.Warning("Still working. Wait or stop it.")
        return gr.skip()
    if action == "start":
        return await start_new(text)
    return await accept_and_run(
        research_id, lambda: engine.answer(research_id, question_id, text), clear_box=True
    )


async def start_new(text: str):
    try:
        research = engine.create(text)
    except RejectedAction as error:
        gr.Warning(str(error))
        return gr.skip()
    start_background(engine.run(research.research_id))
    return render(research.research_id, clear_box=True)


async def choose_option(event: gr.SelectData, research_id: str):
    question_id, action, text = parse_option(event.value)
    accepts = {
        "approve": lambda: engine.approve_plan(research_id, question_id),
        "assume": lambda: engine.continue_with_assumptions(research_id, question_id),
        "answer": lambda: engine.answer(research_id, question_id, text),
    }
    return await accept_and_run(research_id, accepts[action])


def stop_research(research_id: str):
    try:
        engine.cancel(research_id)
    except RejectedAction as error:
        gr.Warning(str(error))
    return render(research_id)


def new_research():
    return render("")


def open_research(research_id: str):
    return render(research_id)


def load_list():
    return {research_list: gr.Radio(choices=list_choices())}


# ---- layout ----

with gr.Blocks(title="AIResearchTool") as ui:
    current_id = gr.State("")
    signature_state = gr.State(())  # what the screen shows now, so the timer can skip identical renders
    shown_question_id = gr.State("")  # the question on screen, so a late double click is rejected

    with gr.Sidebar(label="Researches", open=True, width=240):
        new_button = gr.Button("+  New research", variant="secondary", elem_id="new-button")
        research_list = gr.Radio(
            label="Researches", choices=[], show_label=False, interactive=True, elem_id="research-list"
        )

    with gr.Column(elem_id="center"):
        chat = gr.Chatbot(
            show_label=False, height="70vh", elem_id="chat", layout="panel",
            placeholder="## What do you want to research?",
        )
        with gr.Row(elem_id="composer-row"):
            message_box = gr.Textbox(
                show_label=False, placeholder=ASK_PLACEHOLDER, lines=1, max_lines=4, scale=8, elem_id="composer",
                container=False,
            )
            send_button = gr.Button("↑", variant="primary", scale=0, min_width=46, elem_id="send-button")
            stop_button = gr.Button("Stop", visible=False, size="sm", scale=0, min_width=60, elem_id="stop-button")

    with gr.Sidebar(label="Roadmap", position="right", open=True, width=300):
        gr.Markdown("### Roadmap")
        roadmap_box = gr.HTML()
        with gr.Accordion("Details", open=False):
            log_box = gr.JSON(label="Tool log")

    timer = gr.Timer(TICK_SECONDS)
    outputs = [current_id, shown_question_id, signature_state, research_list, chat, message_box, stop_button, roadmap_box, log_box]

    send_inputs = [message_box, current_id, shown_question_id]
    send_button.click(send_message, send_inputs, outputs, show_progress="hidden")
    message_box.submit(send_message, send_inputs, outputs, show_progress="hidden")
    chat.option_select(choose_option, current_id, outputs, show_progress="hidden")
    stop_button.click(stop_research, current_id, outputs, show_progress="hidden")
    new_button.click(new_research, None, outputs, show_progress="hidden").then(
        None, js="() => document.querySelector('#composer textarea')?.focus()"
    )
    research_list.input(open_research, research_list, outputs, show_progress="hidden")
    timer.tick(tick, [current_id, signature_state], outputs, show_progress="hidden")
    ui.load(load_list, outputs=research_list, show_progress="hidden")

ui.queue(default_concurrency_limit=None)  # two tabs must not wait for each other


def launch(**options) -> None:
    ui.launch(theme=THEME, css=CSS, footer_links=[], **options)


if __name__ == "__main__":
    launch()

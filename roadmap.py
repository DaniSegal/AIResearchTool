"""The roadmap panel: a timeline with one dot per logged step. No Gradio here."""

from html import escape

from contracts import SearchStatus
from state import ResearchState

# Dot colors: purple = the agent, gray = you, coral ring = waiting for you, red = refused or failed.
STYLE = """<style>
.rm{position:relative;font-size:13.5px;line-height:1.4}
.rm-steps{position:relative;display:flex;flex-direction:column;gap:2px}
.rm-steps::before{content:"";position:absolute;left:5px;top:12px;bottom:12px;width:2px;background:rgba(148,163,184,.25)}
.rm details,.rm .running{position:relative;padding:5px 8px 5px 24px;border-radius:8px}
.rm details:hover{background:rgba(148,163,184,.08)}
.rm summary{cursor:pointer;list-style:none}
.rm summary::-webkit-details-marker{display:none}
.rm code{font-family:ui-monospace,Consolas,monospace;font-size:12.5px;background:none;padding:0}
.rm .rest{opacity:.65}
.rm .body{margin-top:4px;opacity:.7;font-size:12.5px;white-space:pre-wrap}
.rm .dot{position:absolute;left:0;top:9px;width:12px;height:12px;border-radius:50%;box-sizing:border-box}
.rm .manager .dot{background:#8b5cf6}
.rm .user .dot{background:#94a3b8}
.rm .ask .dot{border:2.5px solid #fb7185;background:var(--background-fill-primary,#0b0f19)}
.rm .bad .dot{background:#ef4444;border:none}
.rm .bad summary{color:#f87171}
.rm .running{opacity:.85}
.rm .running .dot{border:2px solid #8b5cf6;border-top-color:transparent;animation:rmspin .8s linear infinite}
@keyframes rmspin{to{transform:rotate(360deg)}}
.rm-legend{display:flex;gap:12px;margin-top:14px;font-size:11.5px;opacity:.6}
.rm-legend span{display:inline-flex;align-items:center;gap:5px}
.rm-legend i{width:8px;height:8px;border-radius:50%;display:inline-block;box-sizing:border-box}
</style>"""

LEGEND = (
    '<div class="rm-legend">'
    '<span><i style="background:#8b5cf6"></i>Agent</span>'
    '<span><i style="background:#94a3b8"></i>You</span>'
    '<span><i style="border:2px solid #fb7185"></i>Waiting for you</span>'
    "</div>"
)


def ok_count(research: ResearchState, queries: list[str]) -> int:
    ok_queries = {finding.query for finding in research.findings if finding.status == SearchStatus.ok}
    return sum(1 for query in queries if query in ok_queries)


def user_label(line: dict) -> str:
    question_id = line["input"].get("question_id", "")
    action = line["tool"]
    if action == "approve_plan":
        return f"you · approved v{line['approved_plan_version']}"
    labels = {
        "start": "you · started",
        "answer": f"you · answered {question_id}",
        "continue_with_assumptions": "you · best judgment",
        "cancel": "you · cancelled",
    }
    return labels.get(action, f"you · {action}").strip()


def manager_label(research: ResearchState, line: dict) -> str:
    tool = line["tool"]
    if tool == "plan_research":
        return f"plan_research · v{line['plan_version']}"
    if tool == "ask_user":
        kind = line["input"]["kind"].replace("_", " ")
        return f"ask_user · {kind} · {line['input'].get('question_id', '')}"
    if tool == "search_web":
        queries = line["input"]["queries"]
        return f"search_web · {len(queries)} queries · {ok_count(research, queries)} ok"
    return tool


def box(css_class: str, label: str, body: str) -> str:
    name, _, rest = label.partition(" · ")
    text = f"<code>{escape(name)}</code>" + (f'<span class="rest"> · {escape(rest)}</span>' if rest else "")
    return (
        f'<details class="{css_class}"><summary><span class="dot"></span>{text}</summary>'
        f'<div class="body">{escape(body) or "No details."}</div></details>'
    )


def roadmap_html(research: ResearchState, log_lines: list[dict]) -> str:
    boxes = []
    for line in log_lines:
        if line.get("actor") == "user":
            boxes.append(box("user", user_label(line), line["input"]["detail"]))
            continue
        css_class = "ask" if line["tool"] == "ask_user" else "manager"
        if not line["succeeded"]:
            css_class += " bad"
        boxes.append(box(css_class, manager_label(research, line), line["reason"]))
    if research.visible_step():
        boxes.append(f'<div class="running"><span class="dot"></span>{escape(research.visible_step())}…</div>')
    return f'{STYLE}<div class="rm"><div class="rm-steps">{"".join(boxes)}</div>{LEGEND}</div>'

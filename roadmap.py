"""The roadmap panel: one small box per logged step, joined by arrows. No Gradio here."""

from html import escape

from contracts import SearchStatus
from state import ResearchState

STYLE = """<style>
.rm{display:flex;flex-direction:column;align-items:stretch;gap:0;font-size:13px}
.rm-legend{opacity:.7;font-size:12px;margin-bottom:8px}
.rm details{border:1px solid transparent;border-radius:8px;padding:6px 10px}
.rm summary{cursor:pointer;list-style:none}
.rm summary::-webkit-details-marker{display:none}
.rm code{font-family:ui-monospace,monospace;font-weight:600}
.rm .body{margin-top:6px;opacity:.8;white-space:pre-wrap}
.rm .arrow{text-align:center;opacity:.4;line-height:1.2}
.rm .manager{background:rgba(139,92,246,.15)}
.rm .ask{background:rgba(251,113,95,.15)}
.rm .user{background:rgba(128,128,128,.15)}
.rm .bad{border-color:rgba(239,68,68,.9)}
.rm .running{background:rgba(139,92,246,.08);display:flex;gap:8px;align-items:center}
.rm .spin{width:12px;height:12px;border:2px solid currentColor;border-top-color:transparent;border-radius:50%;animation:rmspin .8s linear infinite}
@keyframes rmspin{to{transform:rotate(360deg)}}
</style>"""

LEGEND = "Purple: manager tool · Coral: waiting for you · Gray: your action · Red outline: refused or failed"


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
    text = f"<code>{escape(name)}</code>" + (f" · {escape(rest)}" if rest else "")
    return (
        f'<details class="{css_class}"><summary>{text}</summary>'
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
        boxes.append(f'<div class="running"><span class="spin"></span>{escape(research.visible_step())}…</div>')
    arrow = '<div class="arrow">↓</div>'
    return f'{STYLE}<div class="rm"><div class="rm-legend">{LEGEND}</div>{arrow.join(boxes)}</div>'

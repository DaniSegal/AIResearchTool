# AIResearchTool

A deep research assistant. A manager AI agent plans, searches the web and writes a report with sources.
It asks the user clarifying questions at key moments, truly pauses while waiting, and resumes the same
research after each answer.

Built on the Lab 4 Deep Research app: its planner, search and
writer agents are reused as tools of a manager agent.

## How it works

![Architecture](docs/architecture.png)

- **The manager decides the order.** It has 4 tools: `plan_research`, `search_web`, `write_report` and
  `ask_user`, and it picks the next tool itself. The code only keeps the state and enforces the rules.
- **3 question points.** Before the first plan, only if details are missing. After every new plan, to
  approve it. After the first findings, only if the user must choose a direction.
- **Pause and resume.** `ask_user` stops the run. The answer is added to the saved conversation, and the
  same manager runs again from that point.
- **One research = one conversation.** Its `research_id` identifies both. The state keeps the original and
  updated request, questions and answers, the plan and its approved version, findings and sources, the open
  question, the report and the counters (`state.py`).
- **Rules in code.** No search before the plan is approved. Limits on searches, question rounds and steps.
  Report sources come only from URLs the search really returned.

## Setup (Windows, PowerShell)

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/).

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv -r requirements.txt
copy .env.example .env
```

Open `.env` and put your OpenAI key after `OPENAI_API_KEY=`. `.env` is git-ignored and never uploaded.

## Run

```powershell
.venv\Scripts\python.exe app.py
```

Open http://127.0.0.1:7860.

- Type a research request and answer the questions in the message box, or click a choice.
- **Approve plan** starts the searches.
- **Stop** cancels a running research.
- The left column lists your researches, and you can switch between them at any time. The right column shows the
  roadmap of every step, and the full log of the research.
- Drag a column edge to resize it, and use the buttons at the top to fold the columns.

## Tests

```powershell
.venv\Scripts\python.exe -m pytest -q
```

110 tests. They use a fake search marked `MOCK` and fake agents, so they are free and need no key.
Acceptance scenarios 5 and 6 are in `tests/test_scenarios_mock.py`.

## Model and versions

| | |
|---|---|
| Model | `gpt-5.4-mini` (all agents) |
| Python | 3.12 |
| openai-agents | 0.15.1 |
| openai | 2.34.0 |
| gradio | 6.14.0 |
| pydantic | 2.13.3 |
| python-dotenv | 1.2.2 |
| pytest / pytest-asyncio | 8.4.2 / 1.2.0 |

## Environment variables

| Variable | Needed | Meaning |
|---|---|---|
| `OPENAI_API_KEY` | yes | Your OpenAI API key |
| `SEARCH_MODE` | no | `real` (default) or `mock` for fake search results marked `MOCK` |

## Run limits

All settings are in `config.py`, and nowhere else.

| Setting | Value | Meaning |
|---|---|---|
| `PLANNED_SEARCHES` | 5 | Searches the planner proposes in a plan |
| `MAX_SEARCHES` | 15 | Web searches per research; failed ones count too |
| `MAX_QUESTION_ROUNDS` | 6 | Times the manager may wait for the user, plan approval included |
| `MAX_QUESTIONS_PER_ROUND` | 3 | Questions in one round |
| `MAX_SEARCH_RETRIES` | 1 | Extra tries for one failed search |
| `MAX_MANAGER_TURNS` | 20 | Manager steps in one run, until it stops or finishes |
| `MAX_AGENT_TURNS` | 5 | Steps of each inner agent (planner, search, writer) |

When a limit is reached, the research ends with an explanation of what was done and what is missing.
Researches are kept in memory while the app runs. A restart clears them, but their logs stay in `logs/`.

## Evidence of runs

- `logs/<research_id>.jsonl` is the tool log: every tool call and user action, with input, output summary,
  success, and the state counters at that moment.
- `logs/<research_id>.state.json` is the saved state, written whenever a research pauses or ends.
- `python evidence.py` lists the saved runs. `python evidence.py <research_id> <name>` exports one to
  `results/<name>/`, writing the transcript, the report, the tool log and the state.
- `results/` holds the real runs that were submitted, and `results/scenarios.md` is the table of the 6
  acceptance scenarios.

## Files

| File | Job |
|---|---|
| `app.py` | Gradio screen and event wiring |
| `views.py`, `roadmap.py` | Text and HTML of the chat and the roadmap |
| `style.css`, `layout.js` | Look of the page; resizing and folding the columns |
| `engine.py` | Starts, resumes and cancels researches. The only place the manager runs |
| `manager.py` | The manager agent and its instructions |
| `tools.py` | The 4 manager tools, the approval gate and the limits |
| `planner.py`, `searcher.py`, `writer.py` | The Lab 4 agents, adapted |
| `citations.py` | Checks citations and builds the report's sources and gaps |
| `contracts.py` | Tool inputs and outputs. `Plan` and `Report` extend Lab 4's `WebSearchPlan` and `ReportData` |
| `state.py` | The research state |
| `store.py` | The researches in memory, one lock each |
| `tool_log.py`, `evidence.py` | Tool log, saved state and export of runs |
| `config.py` | All settings and limits |

# AIResearchTool

A deep research assistant. A manager AI agent plans, searches the web and writes a report.
It asks the user clarifying questions at key moments, pauses while waiting, and resumes
the same research after each answer.

AI Engineering course, Assignment 2 (Dr. Paul Abrahami). Built on the Lab 4 Deep Research app.

## Setup (Windows, PowerShell)

```bash
uv venv --python 3.12 .venv
.venv\Scripts\activate
uv pip install -r requirements.txt
```

Copy `.env.example` to `.env` and put your OpenAI key after `OPENAI_API_KEY=`.
`.env` is ignored by git and is never uploaded.

## Run

```bash
python app.py
```

## Tests

```bash
pytest
```

Tests use a fake search marked `MOCK`, so they are free and need no key.

_More details are added in Sprint 2._

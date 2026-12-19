"""All settings and limits. The only place to change them."""

import os

from dotenv import load_dotenv

load_dotenv(override=True)

MODEL_NAME = "gpt-5.4-mini"
SEARCH_MODE = os.getenv("SEARCH_MODE", "real")  # "real" or "mock"

PLANNED_SEARCHES = 5  # searches the planner proposes
MAX_SEARCHES = 15  # web searches per research
MAX_QUESTION_ROUNDS = 6  # every wait for the user counts, plan approval included
MAX_QUESTIONS_PER_ROUND = 3
MAX_SEARCH_RETRIES = 1  # extra tries for one failed search
MAX_MANAGER_TURNS = 20  # manager steps per run, until it stops or finishes
MAX_AGENT_TURNS = 5  # steps for each inner agent (planner, searcher, writer)

LOG_FOLDER = "logs"
RESULTS_FOLDER = "results"  # exported evidence of runs

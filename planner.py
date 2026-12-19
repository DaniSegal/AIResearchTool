"""Planner: turns the research request into a plan."""

from agents import Agent, Runner

import config
from contracts import Plan

INSTRUCTIONS = f"""
You plan web research. From the research request and any user clarifications or
constraints in the input, write the updated research question, the main topics, and
exactly {config.PLANNED_SEARCHES} web searches, each with a short reason.
Write each search as plain words, without site: or OR operators.
"""

planner_agent = Agent(
    name="Planner",
    instructions=INSTRUCTIONS,
    model=config.MODEL_NAME,
    output_type=Plan,
)


async def make_plan(request_text: str) -> Plan:
    result = await Runner.run(planner_agent, request_text, max_turns=config.MAX_AGENT_TURNS)
    return result.final_output

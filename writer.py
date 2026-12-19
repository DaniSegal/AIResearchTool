"""Writer: turns the findings into the final report."""

from agents import Agent, Runner

import config
from contracts import Report

INSTRUCTIONS = """
You write a structured markdown report for the research question, using ONLY the
findings you are given. Cite sources inline as [S1], [S2] with the given source ids.
Clearly separate the sections Findings, Conclusions and Limitations.
Never invent sources or URLs. Aim for about 800-1200 words.
"""

writer_agent = Agent(
    name="Writer",
    instructions=INSTRUCTIONS,
    model=config.MODEL_NAME,
    output_type=Report,
)


async def write_report(report_input: str) -> Report:
    result = await Runner.run(writer_agent, report_input, max_turns=config.MAX_AGENT_TURNS)
    return result.final_output

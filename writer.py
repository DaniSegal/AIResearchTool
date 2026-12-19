"""Writer: turns the findings into the final report."""

from agents import Agent, Runner

import config
from contracts import Report

INSTRUCTIONS = """
You write a markdown report for the research question, using ONLY the findings you are given.
The markdown_report body has two sections only: "## Findings" and "## Conclusions".
Cite sources inline as [S1], [S2], using only the source ids you were given.
Never invent sources or URLs. Aim for about 800-1200 words.
Do not write assumptions, limitations, gaps or a source list in the body. Put them in the fields
assumptions, limitations and information_gaps. information_gaps are content gaps only: facts you
could not find or confirm. Searches without results are listed by the code, not by you.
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

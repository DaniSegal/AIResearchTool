"""Citations in the report: find them, drop unknown ones, build the final markdown. Pure code."""

import re

from contracts import Report, SearchStatus
from state import ResearchState

# a bracket group of source ids: [S1], [S1, S3] or [S1; S2]; leading spaces are part of the match
CITATION = re.compile(r"([ \t]*)\[(S\d+(?:\s*[,;]\s*S\d+)*)\]")


def markdown_link(title: str, url: str) -> str:
    safe_title = title.replace("[", "\\[").replace("]", "\\]").replace("|", "\\|")
    return f"[{safe_title}](<{url}>)"


def split_ids(group: str) -> list[str]:
    return re.findall(r"S\d+", group)


def cited_ids(text: str) -> list[str]:
    ids: list[str] = []
    for match in CITATION.finditer(text):
        for source_id in split_ids(match.group(2)):
            if source_id not in ids:
                ids.append(source_id)
    return ids


def remove_unknown_citations(text: str, known_ids: list[str]) -> tuple[str, list[str]]:
    removed = [source_id for source_id in cited_ids(text) if source_id not in known_ids]

    def rebuild(match: re.Match) -> str:
        kept = [source_id for source_id in split_ids(match.group(2)) if source_id in known_ids]
        # a group with no known id disappears together with the space before it
        return match.group(1) + "".join(f"[{source_id}]" for source_id in kept) if kept else ""

    return CITATION.sub(rebuild, text), removed


def bullets(items: list[str], empty_text: str) -> str:
    return "\n".join(f"- {item}" for item in items) or empty_text


def search_gap_lines(research: ResearchState) -> list[str]:
    lines = []
    for finding in research.findings:
        if finding.status == SearchStatus.failed:
            lines.append(f'Search "{finding.query}" failed: {finding.error}')
        elif finding.status == SearchStatus.empty:
            lines.append(f'Search "{finding.query}" returned no results')
    return lines


def source_lines(research: ResearchState, ids: list[str]) -> list[str]:
    by_id = {source.source_id: source for source in research.all_sources()}
    lines = []
    for source_id in ids:
        source = by_id[source_id]
        mock = " (MOCK)" if source.is_mock() else ""
        lines.append(f'[{source_id}] {markdown_link(source.title, source.url)} — from search "{source.query}"{mock}')
    return lines


def final_markdown(research: ResearchState, report: Report) -> tuple[str, list[str]]:
    known_ids = [source.source_id for source in research.all_sources()]
    body, removed = remove_unknown_citations(report.markdown_report, known_ids)
    gaps = report.information_gaps + search_gap_lines(research)
    ids = cited_ids(body)
    markdown = "\n\n".join(
        [
            body.strip(),
            "## Assumptions\n" + bullets(report.assumptions, "None stated."),
            "## Limitations\n" + bullets(report.limitations, "None stated."),
            "## Information gaps\n" + bullets(gaps, "None found."),
            "## Sources\n" + bullets(source_lines(research, ids), "None cited."),
        ]
    )
    return markdown, removed

"""In-memory storage of all researches."""

import asyncio
import uuid

from state import ResearchState


class ResearchStore:
    def __init__(self):
        self.researches: dict[str, ResearchState] = {}
        self.locks: dict[str, asyncio.Lock] = {}

    def create(self, request: str) -> ResearchState:
        research_id = f"r-{uuid.uuid4().hex[:6]}"
        research = ResearchState(
            research_id=research_id, original_request=request, updated_request=request
        )
        self.researches[research_id] = research
        self.locks[research_id] = asyncio.Lock()
        return research

    def get(self, research_id: str) -> ResearchState:
        if research_id not in self.researches:
            raise KeyError(f"Unknown research id: {research_id}")
        return self.researches[research_id]

    def lock_for(self, research_id: str) -> asyncio.Lock:
        self.get(research_id)
        return self.locks[research_id]

    def all(self) -> list[ResearchState]:
        return list(self.researches.values())

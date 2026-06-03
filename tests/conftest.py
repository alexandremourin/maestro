"""Shared test fakes: an LLM client and a search backend that need no network/key."""
from __future__ import annotations

import asyncio
import json

import pytest

from maestro.schemas import Source


class FakeLLM:
    """A deterministic LLM stand-in that routes by the role in the system prompt.

    It also tracks how many worker calls run concurrently, so tests can assert the
    workers really execute in parallel.
    """

    def __init__(self, n_subtasks: int = 7, worker_delay: float = 0.0):
        self.n_subtasks = n_subtasks
        self.worker_delay = worker_delay
        self.calls: list[str] = []
        self._active = 0
        self.max_concurrency = 0

    async def complete(self, system: str, user: str, *, temperature: float = 0.2, max_tokens: int = 1500) -> str:
        if "PLANNER" in system:
            self.calls.append("planner")
            subtasks = [
                {"id": i, "question": f"sub-question {i}", "search_query": f"query {i}"}
                for i in range(1, self.n_subtasks + 1)
            ]
            return json.dumps({"subtasks": subtasks})

        if "RESEARCH WORKER" in system:
            self.calls.append("worker")
            self._active += 1
            self.max_concurrency = max(self.max_concurrency, self._active)
            try:
                if self.worker_delay:
                    await asyncio.sleep(self.worker_delay)
            finally:
                self._active -= 1
            return "Worker answer grounded in [1]."

        if "SYNTHESIZER" in system:
            self.calls.append("synth")
            return "# Final report\nMerged findings.\n\n## Sources\n[1] example"

        if "judge" in system.lower():
            self.calls.append("judge")
            return json.dumps({"score": 0.8})

        self.calls.append("flat")
        return "Flat single-pass answer."


class FakeSearch:
    """Returns deterministic fake results; optionally slow or failing."""

    def __init__(self, delay: float = 0.0, fail: bool = False, empty: bool = False):
        self.delay = delay
        self.fail = fail
        self.empty = empty

    async def search(self, query: str, max_results: int = 5) -> list[Source]:
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail:
            raise RuntimeError("search backend exploded")
        if self.empty:
            return []
        return [
            Source(title=f"Result {i} for {query}", url=f"https://ex.com/{i}", snippet="snippet")
            for i in range(1, max_results + 1)
        ]


@pytest.fixture
def fake_llm():
    return FakeLLM()


@pytest.fixture
def fake_search():
    return FakeSearch()

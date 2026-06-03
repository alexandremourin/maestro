"""Typed data structures passed between the agents."""
from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import BaseModel, Field


# --- LLM-structured outputs --------------------------------------------------
class SubTask(BaseModel):
    """One unit of research the planner hands to a worker."""

    id: int = Field(description="1-based index of the sub-task.")
    question: str = Field(description="A focused, self-contained research question.")
    search_query: str = Field(description="A good web search query for this sub-task.")


class Plan(BaseModel):
    """The planner's decomposition of the user's question."""

    subtasks: list[SubTask] = Field(default_factory=list)


# --- Runtime results (plain dataclasses, not LLM-parsed) ---------------------
@dataclass
class Source:
    title: str
    url: str
    snippet: str = ""


@dataclass
class WorkerResult:
    subtask: SubTask
    answer: str
    sources: list[Source] = field(default_factory=list)
    error: str | None = None        # set if the worker timed out or failed
    elapsed_s: float = 0.0


@dataclass
class Report:
    question: str
    plan: Plan
    worker_results: list[WorkerResult]
    final_report: str
    sources: list[Source] = field(default_factory=list)
    elapsed_s: float = 0.0

"""The three agent roles: planner, worker, synthesizer.

Each is a plain async function that takes its dependencies (LLM client, search
backend) as arguments — which is what makes the whole system testable without an
API key: tests pass in fakes.
"""
from __future__ import annotations

import time

from .config import MAX_SUBTASKS, MIN_SUBTASKS, SEARCH_RESULTS_PER_QUERY
from .llm import LLMClient, complete_model
from .prompts import planner_system, synthesizer_system, worker_system
from .schemas import Plan, Source, SubTask, WorkerResult
from .search import SearchBackend


async def plan(llm: LLMClient, question: str) -> Plan:
    """Planner: decompose the question into a bounded set of sub-tasks."""
    result = await complete_model(llm, planner_system(), f"Question: {question}", Plan)

    subtasks = result.subtasks[:MAX_SUBTASKS]  # enforce the upper bound
    if not subtasks:
        # Degrade gracefully: treat the whole question as one sub-task.
        subtasks = [SubTask(id=1, question=question, search_query=question)]
    # Renumber so ids are always 1..n and consistent.
    for i, st in enumerate(subtasks, start=1):
        st.id = i
    return Plan(subtasks=subtasks)


def _format_results(sources: list[Source]) -> str:
    return "\n".join(
        f"[{i}] {s.title}\n    {s.url}\n    {s.snippet}" for i, s in enumerate(sources, start=1)
    )


async def run_worker(
    llm: LLMClient,
    search: SearchBackend,
    subtask: SubTask,
    n_results: int = SEARCH_RESULTS_PER_QUERY,
) -> WorkerResult:
    """Worker: search the web for one sub-task, then summarize with citations."""
    t0 = time.perf_counter()
    sources = await search.search(subtask.search_query, max_results=n_results)

    if not sources:
        return WorkerResult(
            subtask=subtask,
            answer="No web results were found for this sub-question.",
            sources=[],
            error="no_results",
            elapsed_s=time.perf_counter() - t0,
        )

    user = (
        f"Sub-question: {subtask.question}\n\n"
        f"Web search results:\n{_format_results(sources)}"
    )
    answer = await llm.complete(worker_system(), user)
    return WorkerResult(
        subtask=subtask,
        answer=answer.strip(),
        sources=sources,
        elapsed_s=time.perf_counter() - t0,
    )


def consolidate_sources(results: list[WorkerResult]) -> list[Source]:
    """Merge all workers' sources into one de-duplicated list (keyed by URL)."""
    seen: set[str] = set()
    out: list[Source] = []
    for r in results:
        for s in r.sources:
            key = s.url or s.title
            if key and key not in seen:
                seen.add(key)
                out.append(s)
    return out


async def synthesize(llm: LLMClient, question: str, results: list[WorkerResult]) -> str:
    """Synthesizer: merge worker answers into one structured, sourced report."""
    consolidated = consolidate_sources(results)
    source_list = _format_results(consolidated)

    sections = []
    for r in results:
        sections.append(
            f"### Worker {r.subtask.id}: {r.subtask.question}\n"
            f"{r.answer}"
            + (f"\n(note: {r.error})" if r.error else "")
        )
    workers_block = "\n\n".join(sections)

    user = (
        f"Original question: {question}\n\n"
        f"Worker findings:\n{workers_block}\n\n"
        f"Consolidated sources (cite these as [n]):\n{source_list}"
    )
    return (await llm.complete(synthesizer_system(), user, max_tokens=2000)).strip()

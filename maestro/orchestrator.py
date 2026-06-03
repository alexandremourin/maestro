"""The hierarchical orchestrator: planner -> parallel workers -> synthesizer.

The control flow is deliberately explicit (not a black box): a planner produces a
bounded set of sub-tasks, workers run concurrently under a semaphore with a
per-worker timeout, and a synthesizer merges their findings. Every stage emits an
event so a UI/CLI can render the task tree live.
"""
from __future__ import annotations

import asyncio
import time
from typing import AsyncIterator, Callable

from .agents import consolidate_sources, plan, run_worker, synthesize
from .config import MAX_PARALLEL, WORKER_TIMEOUT_S
from .llm import LLMClient
from .schemas import Report, SubTask, WorkerResult
from .search import SearchBackend, get_search_backend


async def _guarded_worker(
    llm: LLMClient, search: SearchBackend, st: SubTask, sem: asyncio.Semaphore
) -> WorkerResult:
    """Run one worker with concurrency + timeout guards; never raises."""
    async with sem:
        try:
            return await asyncio.wait_for(run_worker(llm, search, st), timeout=WORKER_TIMEOUT_S)
        except asyncio.TimeoutError:
            return WorkerResult(st, "Worker timed out before producing an answer.", [], error="timeout")
        except Exception as exc:  # noqa: BLE001 - workers must degrade, not crash the run
            return WorkerResult(st, f"Worker failed: {exc}", [], error=str(exc))


async def astream(
    question: str,
    llm: LLMClient,
    search: SearchBackend | None = None,
) -> AsyncIterator[dict]:
    """Run the pipeline, yielding events; the final event carries the Report."""
    search = search or get_search_backend()
    t0 = time.perf_counter()

    yield {"type": "plan_start", "question": question}
    the_plan = await plan(llm, question)
    yield {"type": "plan_done", "subtasks": the_plan.subtasks}

    # Fan out workers in parallel, bounded by the semaphore.
    sem = asyncio.Semaphore(MAX_PARALLEL)
    tasks = [asyncio.create_task(_guarded_worker(llm, search, st, sem)) for st in the_plan.subtasks]
    for st in the_plan.subtasks:
        yield {"type": "worker_start", "subtask": st}

    results: list[WorkerResult] = []
    for fut in asyncio.as_completed(tasks):
        result = await fut
        results.append(result)
        yield {"type": "worker_done", "result": result}

    results.sort(key=lambda r: r.subtask.id)  # restore plan order for the report

    yield {"type": "synth_start"}
    final = await synthesize(llm, question, results)

    report = Report(
        question=question,
        plan=the_plan,
        worker_results=results,
        final_report=final,
        sources=consolidate_sources(results),
        elapsed_s=time.perf_counter() - t0,
    )
    yield {"type": "report", "report": report}


async def research(
    question: str,
    llm: LLMClient,
    search: SearchBackend | None = None,
    on_event: Callable[[dict], None] | None = None,
) -> Report:
    """Convenience wrapper: run the pipeline and return the final Report."""
    report: Report | None = None
    async for event in astream(question, llm, search):
        if on_event:
            on_event(event)
        if event["type"] == "report":
            report = event["report"]
    assert report is not None
    return report


FLAT_SYSTEM = (
    "You are a research assistant. Answer the user's complex, multi-part question as "
    "completely and accurately as you can in a single pass. Cover every part of the "
    "question with specific detail. Use clear Markdown structure."
)


async def flat_answer(question: str, llm: LLMClient) -> str:
    """Baseline: one agent answers directly, with no planning or web search."""
    return (await llm.complete(FLAT_SYSTEM, question, max_tokens=2000)).strip()

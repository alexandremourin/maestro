"""Tests for the hierarchical orchestrator, fully mocked (no key, no network)."""
import time

import pytest

import maestro.orchestrator as orch
from maestro.agents import plan
from maestro.config import MAX_SUBTASKS
from maestro.orchestrator import astream, research
from tests.conftest import FakeLLM, FakeSearch


async def test_plan_is_bounded_and_renumbered(fake_llm):
    # FakeLLM returns 7 subtasks; planner must clamp to MAX_SUBTASKS.
    p = await plan(fake_llm, "complex question")
    assert len(p.subtasks) == MAX_SUBTASKS
    assert [s.id for s in p.subtasks] == list(range(1, MAX_SUBTASKS + 1))


async def test_research_returns_full_report(fake_llm, fake_search):
    report = await research("complex question", fake_llm, fake_search)
    assert len(report.worker_results) == MAX_SUBTASKS
    assert report.final_report.strip()
    assert report.sources  # consolidated from workers
    assert all(r.error is None for r in report.worker_results)


async def test_workers_run_in_parallel():
    # Each worker sleeps 0.2s; with parallelism total should be ~0.2s, not 5*0.2s.
    llm = FakeLLM(n_subtasks=5, worker_delay=0.2)
    search = FakeSearch()
    t0 = time.perf_counter()
    await research("q", llm, search)
    elapsed = time.perf_counter() - t0
    assert elapsed < 0.6, f"workers not parallel enough: {elapsed:.2f}s"
    assert llm.max_concurrency >= 3


async def test_worker_timeout_degrades_gracefully(monkeypatch):
    # Workers take 0.5s but the timeout is 0.05s -> all time out, run still completes.
    monkeypatch.setattr(orch, "WORKER_TIMEOUT_S", 0.05)
    llm = FakeLLM(n_subtasks=3, worker_delay=0.5)
    report = await research("q", llm, FakeSearch())
    assert len(report.worker_results) == 3
    assert all(r.error == "timeout" for r in report.worker_results)
    assert report.final_report  # synthesizer still runs


async def test_worker_failure_does_not_crash_run(fake_llm):
    report = await research("q", fake_llm, FakeSearch(fail=True))
    assert len(report.worker_results) == MAX_SUBTASKS
    assert all(r.error for r in report.worker_results)


async def test_empty_search_is_handled(fake_llm):
    report = await research("q", fake_llm, FakeSearch(empty=True))
    assert all(r.error == "no_results" for r in report.worker_results)


async def test_event_stream_order(fake_llm, fake_search):
    types = [e["type"] async for e in astream("q", fake_llm, fake_search)]
    assert types[0] == "plan_start"
    assert types[1] == "plan_done"
    assert types[-1] == "report"
    assert "synth_start" in types
    assert types.count("worker_start") == MAX_SUBTASKS
    assert types.count("worker_done") == MAX_SUBTASKS

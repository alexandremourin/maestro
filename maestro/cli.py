"""maestro CLI.

    maestro "your complex question"

Shows the decomposition tree and workers running live, then prints the final
sourced report.
"""
from __future__ import annotations

import argparse
import asyncio
import sys

from .config import has_llm_key, active_provider
from .llm import get_llm
from .orchestrator import astream
from .schemas import Report
from .search import get_search_backend
from .tree import render_plan


def _print(line: str = "") -> None:
    print(line, flush=True)


async def _run(question: str) -> int:
    llm = get_llm()
    search = get_search_backend()
    _print(f"Provider: {active_provider()} · search: {search.__class__.__name__}\n")

    report: Report | None = None
    started: dict[int, str] = {}

    async for event in astream(question, llm, search):
        etype = event["type"]
        if etype == "plan_start":
            _print(f"[planner] decomposing: {question}")
        elif etype == "plan_done":
            subtasks = event["subtasks"]
            _print(f"[planner] {len(subtasks)} sub-tasks:\n")
            _print(render_plan(question, subtasks))
            _print("\n[workers] running in parallel ...")
        elif etype == "worker_start":
            st = event["subtask"]
            started[st.id] = st.question
        elif etype == "worker_done":
            r = event["result"]
            status = r.error or f"ok ({len(r.sources)} sources, {r.elapsed_s:.1f}s)"
            _print(f"  [worker {r.subtask.id}] done — {status}")
        elif etype == "synth_start":
            _print("\n[synthesizer] merging findings ...\n")
        elif etype == "report":
            report = event["report"]

    if report:
        _print("=" * 70)
        _print(report.final_report)
        _print("=" * 70)
        _print(f"\nDone in {report.elapsed_s:.1f}s · {len(report.sources)} unique sources.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="maestro", description="Hierarchical multi-agent research.")
    parser.add_argument("question", help="The complex question to research.")
    args = parser.parse_args(argv)

    if not has_llm_key():
        print(
            "No LLM API key found. Add your key to a .env file:\n"
            "  ANTHROPIC_API_KEY=sk-ant-...   (or OPENAI_API_KEY=...)\n"
            "Web search uses DuckDuckGo and needs no key.",
            file=sys.stderr,
        )
        return 1

    return asyncio.run(_run(args.question))


if __name__ == "__main__":
    raise SystemExit(main())

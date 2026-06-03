"""FLAT vs HIERARCHICAL benchmark.

For each multi-part question we produce two answers:

  * FLAT         — one LLM call answers directly (no planning, no web search).
  * HIERARCHICAL — maestro: planner -> parallel workers (web search) -> synthesizer.

An impartial LLM judge then scores each answer 0..1 on coverage/completeness.
The hypothesis: decomposing + researching in parallel produces more complete,
better-sourced answers than answering in one pass.

Requires an LLM key (the judge and both systems call the model):
    make benchmark      # after putting your key in .env

Outputs numbers + assets/benchmark.png. Web search is keyless (DuckDuckGo).
"""
from __future__ import annotations

import asyncio
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pydantic import BaseModel, Field  # noqa: E402

from maestro.config import ASSETS_DIR, has_llm_key  # noqa: E402
from maestro.llm import complete_model, get_llm  # noqa: E402
from maestro.orchestrator import flat_answer, research  # noqa: E402
from maestro.prompts import judge_system  # noqa: E402
from maestro.search import get_search_backend  # noqa: E402

BENCH_DIR = Path(__file__).resolve().parent
QUESTIONS = BENCH_DIR / "questions.jsonl"


class JudgeScore(BaseModel):
    score: float = Field(description="Coverage/completeness from 0.0 to 1.0.")
    reasoning: str = Field(default="", description="One sentence justification.")


async def judge(llm, question: str, answer: str) -> float:
    user = f"QUESTION:\n{question}\n\nANSWER:\n{answer}"
    result = await complete_model(llm, judge_system(), user, JudgeScore)
    return max(0.0, min(1.0, result.score))


async def run() -> dict:
    llm = get_llm()
    search = get_search_backend()
    questions = [json.loads(l)["question"] for l in QUESTIONS.read_text().splitlines() if l.strip()]

    flat_scores, hier_scores = [], []
    flat_lat, hier_lat = [], []

    for i, q in enumerate(questions, start=1):
        print(f"[{i}/{len(questions)}] {q[:70]}...")

        t = time.perf_counter()
        flat = await flat_answer(q, llm)
        flat_lat.append(time.perf_counter() - t)

        t = time.perf_counter()
        report = await research(q, llm, search)
        hier_lat.append(time.perf_counter() - t)

        fs = await judge(llm, q, flat)
        hs = await judge(llm, q, report.final_report)
        flat_scores.append(fs)
        hier_scores.append(hs)
        print(f"      flat={fs:.2f}  hierarchical={hs:.2f}  (workers={len(report.worker_results)})")

    n = len(questions)
    return {
        "n_questions": n,
        "flat_mean_score": round(statistics.mean(flat_scores), 3),
        "hierarchical_mean_score": round(statistics.mean(hier_scores), 3),
        "flat_wins": sum(f > h for f, h in zip(flat_scores, hier_scores)),
        "hierarchical_wins": sum(h > f for f, h in zip(flat_scores, hier_scores)),
        "ties": sum(abs(h - f) < 1e-9 for f, h in zip(flat_scores, hier_scores)),
        "flat_latency_s_mean": round(statistics.mean(flat_lat), 1),
        "hierarchical_latency_s_mean": round(statistics.mean(hier_lat), 1),
        "per_question": [
            {"question": q, "flat": fs, "hierarchical": hs}
            for q, fs, hs in zip(questions, flat_scores, hier_scores)
        ],
    }


def make_chart(results: dict, out_path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6.4, 4.4))
    labels = ["FLAT\n(single agent)", "HIERARCHICAL\n(maestro)"]
    vals = [results["flat_mean_score"], results["hierarchical_mean_score"]]
    bars = ax.bar(labels, vals, color=["#9aa0a6", "#2f7de1"], width=0.55)
    ax.bar_label(bars, fmt="%.2f", padding=4, fontweight="bold")
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("LLM-judge coverage score")
    ax.set_title(
        f"Coverage on {results['n_questions']} multi-part questions\n"
        f"(hierarchical wins {results['hierarchical_wins']}/{results['n_questions']})",
        fontsize=12,
        fontweight="bold",
    )
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=130)
    print(f"\nChart saved to {out_path}")


def main() -> None:
    if not has_llm_key():
        print(
            "No LLM key found. This benchmark needs an LLM (judge + both systems).\n"
            "Add ANTHROPIC_API_KEY (or OPENAI_API_KEY) to .env, then run `make benchmark`.\n"
            "Web search itself is keyless (DuckDuckGo)."
        )
        sys.exit(1)

    results = asyncio.run(run())
    print("\n== Results ==")
    print(f"  FLAT mean coverage:         {results['flat_mean_score']}")
    print(f"  HIERARCHICAL mean coverage: {results['hierarchical_mean_score']}")
    print(f"  hierarchical wins: {results['hierarchical_wins']}/{results['n_questions']}")
    print(f"  latency: flat {results['flat_latency_s_mean']}s · hierarchical {results['hierarchical_latency_s_mean']}s")

    out_json = ASSETS_DIR / "benchmark_results.json"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Results written to {out_json}")
    make_chart(results, ASSETS_DIR / "benchmark.png")


if __name__ == "__main__":
    main()

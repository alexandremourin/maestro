# maestro

**Ask a hard question once — a team of AI agents splits it up, researches the parts in parallel, and hands back one sourced report.**

`maestro` is a hierarchical multi-agent researcher. A **planner** breaks your
question into focused sub-tasks, **workers** research each one in parallel (real web
search + read + summarize), and a **synthesizer** merges everything into a single,
cited report — with the decomposition tree shown live.

### The problem

Ask one agent a complex, multi-part question ("compare X and Y on cost, safety, and
ecosystem") and it answers in a single pass — skimming each part, mixing up details,
and citing nothing. Breadth and traceability suffer.

### What maestro does

- **Plans**: a planner decomposes the question into 3–5 focused, non-overlapping
  sub-tasks.
- **Researches in parallel**: workers run concurrently (asyncio), each doing its own
  web search → read → summarize for one sub-task.
- **Stays grounded**: every worker cites the sources it actually used.
- **Synthesizes**: a synthesizer fuses the worker findings into one structured report
  with a consolidated source list.
- **Shows its work**: the plan → sub-tasks → results tree is rendered live, and the
  whole thing is **bounded** (fan-out, depth, per-worker timeout) so it always
  terminates at controlled cost.

<p align="center">
  <img src="assets/benchmark.png" alt="FLAT vs HIERARCHICAL coverage" width="540">
</p>

### Why it matters

Decomposing and parallelizing produces answers that are **more complete** (every part
of the question gets a dedicated researcher) and **more traceable** (every claim is
sourced) — without making you wait for sub-tasks to run one after another. The
benchmark below quantifies the coverage gain over a single-agent baseline.

---

## FLAT vs HIERARCHICAL — the benchmark

`make benchmark` runs 10 multi-part questions through two systems and has an impartial
**LLM judge** score each answer 0–1 on **coverage/completeness**:

- **FLAT** — one LLM call answers directly (no planning, no search).
- **HIERARCHICAL** — maestro (planner → parallel workers with web search → synthesizer).

It then plots the average scores (`assets/benchmark.png`) and writes raw numbers to
`assets/benchmark_results.json`. The chart shipped in this repo is a **schematic
placeholder** — running `make benchmark` with your key overwrites it with real
results. (The benchmark needs a key because it calls the model; web search itself is
keyless.)

---

## Architecture

```
                       ┌──────────────┐
   complex question ─> │   PLANNER    │  decompose -> 3-5 sub-tasks (bounded)
                       └──────┬───────┘
              ┌───────────────┼───────────────┐         workers run in PARALLEL
        ┌─────▼─────┐   ┌─────▼─────┐   ┌─────▼─────┐    (asyncio, semaphore-capped,
        │ WORKER 1  │   │ WORKER 2  │   │ WORKER n  │     per-worker timeout)
        │ search+   │   │ search+   │   │ search+   │
        │ read+sum  │   │ read+sum  │   │ read+sum  │
        └─────┬─────┘   └─────┬─────┘   └─────┬─────┘
              └───────────────┼───────────────┘
                       ┌──────▼───────┐
                       │ SYNTHESIZER  │  merge -> one sourced report
                       └──────────────┘
```

| Piece        | Choice                                          | Why                                   |
|--------------|-------------------------------------------------|---------------------------------------|
| Orchestration| custom explicit asyncio pipeline                | inspectable, bounded, easy to test    |
| LLM          | Anthropic Claude (primary) · OpenAI (fallback)  | bring your **own** key                |
| Web search   | DuckDuckGo by default (**no key**); Tavily/Exa optional | runs out of the box           |
| Parallelism  | asyncio + semaphore + per-worker timeout        | fast, bounded, degrades gracefully    |

Everything the agents need is injected (LLM client, search backend), so the whole
system is **testable without an API key** — the test suite mocks the model and runs
offline.

### Example: live decomposition tree

```text
maestro
└─ Compare BEVs and hydrogen fuel-cell cars on cost, range, and emissions
   ├─ [1] What are the upfront and running costs of each?   (ok · 5 sources · 2.3s)
   │       BEVs have higher upfront cost but lower running cost [1][3]...
   ├─ [2] How do driving range and refuelling compare?      (ok · 5 sources · 2.1s)
   │       Hydrogen refuels in minutes; BEV range has grown to... [2][4]
   └─ [3] What is the lifecycle carbon footprint of each?    (ok · 4 sources · 2.6s)
           Well-to-wheel emissions depend on the electricity / hydrogen source [5]
```

> _Screenshot placeholder — add a capture of maestro running here._
> `assets/screenshot.png`

---

## Run it yourself

```bash
# 1. Clone & install
git clone https://github.com/alexandremourin/maestro.git
cd maestro
make install        # or: python3.11 -m venv .venv && .venv/bin/pip install -r requirements.txt

# 2. Add YOUR key (web search needs none; the agents do)
cp .env.example .env
#   edit .env: ANTHROPIC_API_KEY=sk-ant-...   (OPENAI_API_KEY also works)

# 3. Research a question
make run Q="Compare BEVs and hydrogen cars on cost, range, and lifecycle emissions"
#   or: .venv/bin/python -m maestro.cli "your question"

# 4. Benchmark FLAT vs HIERARCHICAL (+ chart), and run tests
make benchmark      # needs your key
make test           # runs WITHOUT a key (LLM is mocked)
```

Without a key the CLI prints a clear message telling you to add one. Web search
defaults to DuckDuckGo; set `MAESTRO_SEARCH_BACKEND=tavily` (+ `TAVILY_API_KEY`) or
`exa` to switch.

---

## Based on SkyworkAI/DeepResearchAgent — what I changed / added

maestro was inspired by
[**SkyworkAI/DeepResearchAgent**](https://github.com/SkyworkAI/DeepResearchAgent)
(a hierarchical agent framework) — studied, then reimplemented as a small, focused,
inspectable system. What's mine:

- **An explicit, bounded planner→workers→synthesizer topology** instead of a general
  framework: a fixed three-role pipeline with hard limits on fan-out
  (`MAX_SUBTASKS`), concurrency (`MAX_PARALLEL`), depth (`MAX_DEPTH`), and a
  per-worker timeout — so runs always terminate at predictable cost.
- **Parallel async workers** with graceful degradation: a worker that times out or
  whose search fails returns a marked partial result; the run never crashes.
- **A live task-decomposition tree** so you can see the plan, the workers, and their
  status as it happens.
- **A FLAT-vs-HIERARCHICAL benchmark the original doesn't ship**: 10 multi-part
  questions, LLM-as-judge coverage scoring, and a chart proving the hierarchy gains.
- **Keyless-by-default web search** (DuckDuckGo) with optional Tavily/Exa, and a
  fully **mockable** design so the test suite runs with no API key.

## License

[MIT](LICENSE) © 2026 Alexandre Mourin.

*Educational project. Inspired by SkyworkAI/DeepResearchAgent; the topology,
orchestrator, agents, search layer, benchmark, and CLI here are original work.*

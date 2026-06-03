"""ASCII rendering of the task-decomposition tree."""
from __future__ import annotations

from .schemas import Report, SubTask, WorkerResult


def _status(result: WorkerResult | None) -> str:
    if result is None:
        return "..."
    if result.error == "timeout":
        return "timeout"
    if result.error:
        return "failed"
    return f"ok · {len(result.sources)} sources · {result.elapsed_s:.1f}s"


def render_plan(question: str, subtasks: list[SubTask]) -> str:
    """Tree of the plan before workers have run."""
    lines = ["maestro", f"└─ {question}"]
    for i, st in enumerate(subtasks):
        branch = "├─" if i < len(subtasks) - 1 else "└─"
        lines.append(f"   {branch} [{st.id}] {st.question}")
    return "\n".join(lines)


def render_tree(report: Report, answer_preview: int = 140) -> str:
    """Full tree: question -> sub-tasks -> worker status + answer preview."""
    by_id = {r.subtask.id: r for r in report.worker_results}
    lines = ["maestro", f"└─ {report.question}"]
    subtasks = report.plan.subtasks
    for i, st in enumerate(subtasks):
        last = i == len(subtasks) - 1
        branch = "├─" if not last else "└─"
        pad = "│  " if not last else "   "
        result = by_id.get(st.id)
        lines.append(f"   {branch} [{st.id}] {st.question}  ({_status(result)})")
        if result and result.answer:
            preview = result.answer.replace("\n", " ").strip()
            if len(preview) > answer_preview:
                preview = preview[:answer_preview] + "…"
            lines.append(f"   {pad}    {preview}")
    return "\n".join(lines)

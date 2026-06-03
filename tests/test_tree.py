"""Tests for the task-tree rendering and search backend selection."""
from maestro.schemas import Plan, Report, SubTask, WorkerResult, Source
from maestro.search import DuckDuckGoBackend, get_search_backend
from maestro.tree import render_plan, render_tree


def _report():
    subtasks = [
        SubTask(id=1, question="What is X?", search_query="x"),
        SubTask(id=2, question="What is Y?", search_query="y"),
    ]
    results = [
        WorkerResult(subtasks[0], "X is a thing.", [Source("t", "u")], elapsed_s=1.2),
        WorkerResult(subtasks[1], "Timed out.", [], error="timeout", elapsed_s=0.0),
    ]
    return Report("Compare X and Y", Plan(subtasks=subtasks), results, "Final.", [Source("t", "u")])


def test_render_plan_lists_subtasks():
    out = render_plan("Compare X and Y", _report().plan.subtasks)
    assert "Compare X and Y" in out
    assert "[1] What is X?" in out
    assert "[2] What is Y?" in out


def test_render_tree_shows_status():
    out = render_tree(_report())
    assert "What is X?" in out
    assert "ok" in out          # successful worker
    assert "timeout" in out     # degraded worker
    assert "X is a thing." in out  # answer preview


def test_default_search_backend_is_keyless():
    assert isinstance(get_search_backend(), DuckDuckGoBackend)
    assert isinstance(get_search_backend("unknown"), DuckDuckGoBackend)

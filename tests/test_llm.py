"""Tests for JSON extraction and structured completion (no API key)."""
from maestro.llm import complete_model, extract_json
from maestro.schemas import Plan


def test_extract_json_plain():
    assert extract_json('{"a": 1}') == '{"a": 1}'


def test_extract_json_with_fence_and_prose():
    text = 'Sure! Here it is:\n```json\n{"a": [1, 2]}\n```\nHope that helps.'
    assert extract_json(text) == '{"a": [1, 2]}'


def test_extract_json_array():
    assert extract_json("noise [1, 2, 3] more") == "[1, 2, 3]"


def test_extract_json_nested_braces():
    assert extract_json('x {"a": {"b": 1}} y') == '{"a": {"b": 1}}'


async def test_complete_model_parses_plan(fake_llm):
    plan = await complete_model(fake_llm, "You are the PLANNER.", "Question: x", Plan)
    assert isinstance(plan, Plan)
    assert len(plan.subtasks) == 7  # FakeLLM default

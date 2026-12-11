"""Tests for src.planner — the deterministic rule-based planner."""

import pytest

from src.planner import (
    NUMBERS_FROM_LAST_STEP,
    RESULT_FROM_LAST_STEP,
    plan,
)


def _tools(p):
    return [s.tool for s in p.steps]


def test_plan_for_notes_total():
    p = plan("Add up the monthly costs in notes and save the total")
    assert _tools(p) == ["notes", "calculator", "notes"]
    assert p.steps[0].args == {"action": "read"}
    # No numbers in the task, so the calculator waits for the notes.
    assert p.steps[1].args["expression"] == NUMBERS_FROM_LAST_STEP
    assert p.steps[2].args["action"] == "write"
    assert p.steps[2].args["text"] == RESULT_FROM_LAST_STEP


def test_plan_for_calculation_with_numbers():
    p = plan("Add 25000 and 500")
    assert _tools(p) == ["calculator"]
    assert p.steps[0].args["expression"] == "25000 + 500"


def test_plan_for_search():
    p = plan("Search the guide for the laptop price")
    assert _tools(p) == ["search"]
    assert "laptop" in p.steps[0].args["query"]


def test_plan_for_reading_a_file():
    p = plan("Read guide.md and tell me what it says")
    assert _tools(p)[0] == "file_reader"
    assert p.steps[0].args["path"] == "guide.md"


def test_plan_for_plain_save():
    p = plan("Save buy milk to notes")
    assert _tools(p) == ["notes"]
    assert p.steps[0].args == {"action": "write", "text": "buy milk"}


def test_plan_fallback_is_search():
    p = plan("What is Retrieval-Augmented Generation?")
    assert _tools(p) == ["search"]


def test_plan_is_deterministic():
    a = plan("Add up the monthly costs in notes and save the total")
    b = plan("Add up the monthly costs in notes and save the total")
    assert a.as_dict() == b.as_dict()


def test_plan_rejects_empty_task():
    with pytest.raises(ValueError):
        plan("   ")

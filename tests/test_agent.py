"""Tests for src.agent — the plan -> act -> check -> retry loop."""

import pytest

import src.config as cfg
from src.agent import Agent
from src.tools import ToolResult, default_registry

COSTS = (
    "Internet: 3000 PKR\n"
    "Electricity: 4500 PKR\n"
    "Mobile: 1200 PKR\n"
    "Transport: 2000 PKR\n"
    "Groceries: 8000 PKR\n"
)


@pytest.fixture()
def notes_file(tmp_path, monkeypatch):
    """Point the notes tool at a throwaway file with sample costs."""
    notes = tmp_path / "notes.md"
    notes.write_text(COSTS, encoding="utf-8")
    monkeypatch.setattr(cfg, "NOTES_FILE", notes)
    return notes


def test_task_succeeds_first_try(notes_file):
    agent = Agent()
    result = agent.run("Add 25000 and 500")
    assert result.success
    assert result.attempts_used == 1
    assert "25500" in result.answer
    assert len(result.trace) == 1
    assert result.trace[0].passed is True
    assert result.trace[0].tool == "calculator"


def test_notes_task_end_to_end(notes_file):
    agent = Agent()
    result = agent.run("Add up the monthly costs in notes and save the total")
    assert result.success
    assert result.attempts_used == 1
    # 3000 + 4500 + 1200 + 2000 + 8000 = 18700
    assert "18700" in result.answer
    assert "18700" in notes_file.read_text(encoding="utf-8")
    # The trace shows every step: read, calculate, save.
    assert [t.tool for t in result.trace] == ["notes", "calculator", "notes"]
    assert all(t.passed for t in result.trace)


def test_search_task_end_to_end():
    agent = Agent()
    result = agent.run("Search the guide for the laptop price")
    assert result.success
    assert "85000" in result.answer


def test_agent_retries_and_succeeds_after_first_failure():
    """A tool that fails once, then works: the agent retries and wins."""
    registry = default_registry()
    calls = {"n": 0}
    real_calc = registry._tools["calculator"].func

    def flaky_calculator(expression: str) -> ToolResult:
        calls["n"] += 1
        if calls["n"] == 1:
            return ToolResult(success=False,
                              error="pretend the calculator broke")
        return real_calc(expression=expression)

    registry.register("calculator", "Flaky calculator for the test.",
                      flaky_calculator)
    agent = Agent(registry=registry)
    result = agent.run("Add 2 and 3")
    assert result.success
    assert result.attempts_used == 2
    assert "5" in result.answer
    assert result.trace[0].passed is False
    assert result.trace[1].passed is True
    assert "calculator broke" in result.trace[0].error


def test_agent_reports_failure_honestly_after_max_attempts():
    """A tool that always fails: the agent gives up and says so."""
    registry = default_registry()
    registry.register(
        "calculator", "Always fails.",
        lambda expression: ToolResult(success=False,
                                      error="calculator is down"))
    agent = Agent(registry=registry, max_attempts=3)
    result = agent.run("Add 2 and 3")
    assert not result.success
    assert result.attempts_used == 3
    assert "could not finish" in result.answer.lower()
    assert "calculator is down" in result.answer
    # Three attempts, one failed step each, all recorded in the trace.
    assert len(result.trace) == 3
    assert all(not t.passed for t in result.trace)


def test_agent_rejects_bad_max_attempts():
    with pytest.raises(ValueError):
        Agent(max_attempts=0)


def test_agent_rejects_empty_task():
    with pytest.raises(ValueError):
        Agent().run("   ")

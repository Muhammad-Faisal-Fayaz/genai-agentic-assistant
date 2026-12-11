"""Tests for Day 2 — persistent memory (notes + past tasks).

The key promise: memory survives between runs. That is proven three
ways — a fresh ``Memory`` instance, a fresh ``Agent``, and a fresh
Python subprocess that only shares the memory file on disk.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from src.agent import Agent
from src.memory import Memory
from src.planner import plan
from src.tools import default_registry

PROJECT_ROOT = Path(__file__).resolve().parent.parent


# --- notes ---------------------------------------------------------------


def test_remember_note_then_read_it_back(tmp_path):
    memory = Memory(tmp_path / "memory.json")
    entry = memory.remember_note("Laptop budget is 85000 PKR")
    assert entry["text"] == "Laptop budget is 85000 PKR"
    assert entry["created_at"]
    assert [n["text"] for n in memory.notes()] == [
        "Laptop budget is 85000 PKR"]


def test_note_survives_a_fresh_instance(tmp_path):
    path = tmp_path / "memory.json"
    Memory(path).remember_note("Exam is on Friday")
    # A new instance = a new run: it only has the file on disk.
    assert Memory(path).recall("exam")["notes"][0]["text"] == \
        "Exam is on Friday"


def test_remember_rejects_empty_text(tmp_path):
    with pytest.raises(ValueError):
        Memory(tmp_path / "memory.json").remember_note("   ")


def test_missing_or_damaged_file_means_empty_memory(tmp_path):
    assert Memory(tmp_path / "missing.json").notes() == []
    damaged = tmp_path / "memory.json"
    damaged.write_text("this is not json", encoding="utf-8")
    assert Memory(damaged).past_tasks() == []


# --- past tasks ------------------------------------------------------------


def test_record_and_list_past_tasks_newest_first(tmp_path):
    memory = Memory(tmp_path / "memory.json")
    memory.record_task("Add 2 and 3", success=True,
                       answer="Done. 2 + 3 = 5.", attempts=1)
    memory.record_task("Search for zebra", success=False,
                       answer="I could not finish.", attempts=3)
    tasks = Memory(tmp_path / "memory.json").past_tasks()
    assert [t["task"] for t in tasks] == ["Search for zebra",
                                           "Add 2 and 3"]
    assert tasks[1]["success"] is True
    assert tasks[0]["attempts"] == 3


def test_recall_matches_notes_and_tasks(tmp_path):
    memory = Memory(tmp_path / "memory.json")
    memory.remember_note("Laptop budget is 85000 PKR")
    memory.remember_note("Exam is on Friday")
    memory.record_task("Search the guide for the laptop price",
                       success=True, answer="85000 PKR", attempts=1)
    found = memory.recall("laptop")
    assert [n["text"] for n in found["notes"]] == [
        "Laptop budget is 85000 PKR"]
    assert len(found["tasks"]) == 1
    # Empty query recalls everything.
    everything = memory.recall()
    assert len(everything["notes"]) == 2
    assert len(everything["tasks"]) == 1


def test_clear_forgets_everything(tmp_path):
    memory = Memory(tmp_path / "memory.json")
    memory.remember_note("secret")
    memory.clear()
    assert memory.notes() == []
    assert json.loads((tmp_path / "memory.json").read_text()) == {
        "notes": [], "tasks": []}


# --- agent + planner integration --------------------------------------------


def test_agent_records_tasks_for_the_next_run(tmp_path):
    path = tmp_path / "memory.json"
    first_run = Agent(memory=Memory(path))
    assert first_run.run("Add 25000 and 500").success
    # A brand-new agent (a new run) can recall the earlier task.
    second_run = Agent(memory=Memory(path))
    result = second_run.run("What past tasks do you remember?")
    assert result.success
    assert "Add 25000 and 500" in result.answer


def test_agent_remember_and_recall_across_runs(tmp_path):
    path = tmp_path / "memory.json"
    Agent(memory=Memory(path)).run(
        "Remember that my laptop budget is 85000 PKR")
    result = Agent(memory=Memory(path)).run(
        "What do you remember about laptop?")
    assert result.success
    assert "85000" in result.answer


def test_memory_survives_a_fresh_process(tmp_path):
    path = tmp_path / "memory.json"
    Memory(path).remember_note("Written by the parent process")
    code = (
        "import sys; sys.path.insert(0, {root!r});"
        "from src.memory import Memory;"
        "print(Memory({path!r}).recall('parent')['notes'][0]['text'])"
    ).format(root=str(PROJECT_ROOT), path=str(path))
    out = subprocess.run([sys.executable, "-c", code],
                         capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "Written by the parent process"


def test_planner_memory_intents():
    remember = plan("Remember that the exam is on Friday")
    assert [(s.tool, s.args["action"]) for s in remember.steps] == [
        ("memory", "remember")]
    assert remember.steps[0].args["text"] == "the exam is on Friday"
    past = plan("What past tasks do you remember?")
    assert past.steps[0].args["action"] == "past_tasks"
    recall = plan("What do you remember about laptop?")
    assert recall.steps[0].args == {"action": "recall",
                                    "query": "laptop"}


def test_memory_tool_through_registry(tmp_path, monkeypatch):
    import src.config as cfg
    monkeypatch.setattr(cfg, "MEMORY_FILE", tmp_path / "memory.json")
    registry = default_registry()
    saved = registry.call("memory", action="remember",
                          text="Buy a Python book")
    assert saved.success
    found = registry.call("memory", action="recall", query="python")
    assert found.success
    assert found.output["notes"][0]["text"] == "Buy a Python book"
    bad = registry.call("memory", action="forget")
    assert not bad.success

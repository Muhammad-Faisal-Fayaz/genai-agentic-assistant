"""A small deterministic planner — no LLM, no API key.

The planner reads the task, looks for simple keywords, and turns the
task into a short ordered list of tool calls. It is rule-based on
purpose: every plan it makes can be explained in one sentence, and the
same task always gives the same plan.

How a task becomes a plan
-------------------------
1. Look for a file name (``something.md`` / ``something.txt``) -> read
   that file first, so later steps can use what it says.
2. "search" / "find" / "look up" -> search the sample documents.
3. "notes" / "my notes" -> read the notes file.
4. "add" / "sum" / "total" / "calculate" -> calculate. If the task
   itself has numbers (``"add 3000 and 4500"``) they go straight into
   the expression; if it does not (``"add up the costs in my notes"``)
   the expression is the placeholder ``"$numbers_from_last_step"`` and
   the agent fills it in from the previous tool's output at run time.
5. "remember ..." -> save a fact to persistent memory; "what do you
   remember" / "past tasks" / "recall" -> read it back (Day 2).
6. "save" / "write ... to notes" / "note down" -> save a line to notes.
   When the task is a calculation that should be saved, the saved line
   is the placeholder ``"$result_from_last_step"`` and the agent fills
   it in from the calculator's answer.

When no keyword matches, the planner falls back to one search step
using the task itself as the query — searching is the safest first
move for a question it does not understand.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src import config

# Placeholders the agent resolves at run time (see src/agent.py).
NUMBERS_FROM_LAST_STEP = "$numbers_from_last_step"
RESULT_FROM_LAST_STEP = "$result_from_last_step"


@dataclass
class PlanStep:
    """One tool call in a plan."""

    tool: str
    args: dict
    reason: str = ""

    def as_dict(self) -> dict:
        return {"tool": self.tool, "args": dict(self.args),
                "reason": self.reason}


@dataclass
class Plan:
    """A whole plan: the task, its ordered steps, and why."""

    task: str
    steps: list[PlanStep] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"task": self.task,
                "steps": [s.as_dict() for s in self.steps]}


_FILE_RE = re.compile(r"([a-z0-9_\-]+\.(?:md|txt))", re.IGNORECASE)
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")

_CALC_WORDS = ("add", "sum", "total", "calculate", "plus", "multiply",
               "subtract")
_SEARCH_WORDS = ("search", "find", "look up", "lookup", "what does",
                 "what is", "tell me about")
_SAVE_WORDS = ("save", "note down", "write down", "record")


def _has_word(task: str, words: tuple[str, ...]) -> bool:
    return any(w in task for w in words)


def _numbers_in(task: str) -> list[str]:
    return _NUMBER_RE.findall(task)


def plan(task: str) -> Plan:
    """Turn a task string into an ordered plan of tool calls.

    Raises ``ValueError`` for an empty task, and when the plan would
    be longer than ``config.MAX_STEPS``.
    """
    if not isinstance(task, str) or not task.strip():
        raise ValueError("planner needs a non-empty task string.")
    task = task.strip()
    lower = task.lower()
    steps: list[PlanStep] = []

    # 0. Memory (Day 2) — checked first, because "remember ..." and
    # "what do you remember" should never fall through to search/save.
    if lower.startswith(("remember ", "remember that ")):
        text = re.sub(r"^remember\s+(that\s+)?", "", task,
                      flags=re.IGNORECASE).strip(" .")
        return Plan(task=task, steps=[PlanStep(
            tool="memory", args={"action": "remember", "text": text},
            reason=f"Save '{text}' to persistent memory.")])
    if ("past tasks" in lower or "previous tasks" in lower
            or "what did i ask" in lower):
        return Plan(task=task, steps=[PlanStep(
            tool="memory", args={"action": "past_tasks"},
            reason="List the tasks remembered from earlier runs.")])
    if "remember" in lower or "recall" in lower:
        query = re.sub(r".*\b(?:remember|recall)\b\s*(?:about\s+)?",
                       "", lower).strip(" ?.")
        return Plan(task=task, steps=[PlanStep(
            tool="memory",
            args={"action": "recall", "query": query},
            reason="Recall matching notes and past tasks from memory.")])

    # 1. A named file is read first — later steps may need its content.
    file_match = _FILE_RE.search(lower)
    file_name = file_match.group(1) if file_match else None
    if file_name and ("read" in lower or "open" in lower or "in " in lower):
        steps.append(PlanStep(
            tool="file_reader", args={"path": file_name},
            reason=f"Read {file_name} so the answer can use what it says."))

    # 2. Search the documents.
    if _has_word(lower, _SEARCH_WORDS):
        query = re.sub(r"^(search|find|look up|lookup)\s+(for\s+)?",
                       "", lower).strip(" ?.")
        steps.append(PlanStep(
            tool="search", args={"query": query or task},
            reason=f"Search the documents for '{query or task}'."))

    # 3. Read the notes when the task mentions them. A plain "save X to
    # notes" does not need a read first; a calculation over the notes
    # does.
    mentions_notes = "note" in lower or "notes" in lower
    plain_save = _has_word(lower, _SAVE_WORDS) and not _has_word(
        lower, _CALC_WORDS)
    if mentions_notes and not plain_save:
        steps.append(PlanStep(
            tool="notes", args={"action": "read"},
            reason="Read the notes file — the task refers to it."))

    # 4. Calculate.
    if _has_word(lower, _CALC_WORDS):
        numbers = _numbers_in(task)
        if len(numbers) >= 2:
            expression = " + ".join(numbers)
            reason = (f"Add the numbers from the task: "
                      f"{' + '.join(numbers)}.")
        elif len(numbers) == 1 and "plus" in lower:
            expression = numbers[0]
            reason = "Use the number from the task."
        else:
            expression = NUMBERS_FROM_LAST_STEP
            reason = ("Add up the numbers found in the previous step's "
                      "output.")
        steps.append(PlanStep(
            tool="calculator", args={"expression": expression},
            reason=reason))

    # 5. Save the result to notes.
    if _has_word(lower, _SAVE_WORDS) or (
            mentions_notes and _has_word(lower, _CALC_WORDS)):
        if _has_word(lower, _CALC_WORDS):
            text = RESULT_FROM_LAST_STEP
            reason = "Save the calculated total to the notes."
        else:
            # "Save <the rest of the sentence> to notes" — keep the
            # words after "save" as the note text.
            text = re.sub(r"^(please\s+)?(save|note down|write down|record)\s+",
                          "", lower).strip(" .")
            text = re.sub(r"\s+(to|in)\s+(my\s+)?notes?$", "", text)
            reason = f"Save '{text}' to the notes."
        steps.append(PlanStep(
            tool="notes", args={"action": "write", "text": text},
            reason=reason))

    # Fallback: a task with no keyword gets one search step.
    if not steps:
        steps.append(PlanStep(
            tool="search", args={"query": task},
            reason="No keyword matched, so search the documents for the "
                   "task itself."))

    if len(steps) > config.MAX_STEPS:
        raise ValueError(
            f"plan has {len(steps)} steps, over the limit of "
            f"{config.MAX_STEPS}.")
    return Plan(task=task, steps=steps)

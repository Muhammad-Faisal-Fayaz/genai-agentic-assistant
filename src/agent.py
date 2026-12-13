"""The agent loop: plan -> act -> check -> retry.

This is the heart of the project. Given a task in plain English, the
:class:`Agent`:

1. **Plans** — asks the planner for an ordered list of tool calls.
2. **Acts** — calls each tool in order, one step at a time.
3. **Checks** — after each tool call, looks at the result. A failed
   tool call (``success=False``) means the step did not pass.
4. **Retries** — when a step fails, the agent tries the whole plan
   again from the start, up to ``config.MAX_ATTEMPTS`` attempts in
   total. If it still fails, it says so honestly instead of inventing
   an answer.

Everything is recorded in a step-by-step **trace**, so you can see
exactly what the agent planned, which tools it called, what each one
returned, and whether the check passed. The final answer is built
only from real tool output — never guessed.

Run it from the project root::

    python -m src.agent "Add up the monthly costs in notes and save the total"
"""

from __future__ import annotations

import re
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from src import config
from src.planner import (
    NUMBERS_FROM_LAST_STEP,
    RESULT_FROM_LAST_STEP,
    PlanStep,
    plan,
)
from src.memory import Memory
from src.tools import ToolRegistry, ToolResult, default_registry


@dataclass
class StepTrace:
    """One executed step, as recorded in the trace."""

    attempt: int
    step_index: int
    tool: str
    args: dict
    output: Any = None
    error: str | None = None
    passed: bool = False

    def as_dict(self) -> dict:
        return {"attempt": self.attempt, "step_index": self.step_index,
                "tool": self.tool, "args": dict(self.args),
                "output": self.output, "error": self.error,
                "passed": self.passed}


@dataclass
class AgentResult:
    """The outcome of one task: answer, success flag, and full trace."""

    task: str
    success: bool
    answer: str
    attempts_used: int
    trace: list[StepTrace] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"task": self.task, "success": self.success,
                "answer": self.answer, "attempts_used": self.attempts_used,
                "trace": [t.as_dict() for t in self.trace]}


class Agent:
    """Plans a task, acts with tools, checks each result, retries on failure."""

    def __init__(self, registry: ToolRegistry | None = None,
                 max_attempts: int = config.MAX_ATTEMPTS,
                 memory: Memory | None = None) -> None:
        self.registry = registry or default_registry()
        # Day 2: every finished task is recorded in persistent memory,
        # so a later run can recall it. Tests inject a throwaway one.
        self.memory = memory if memory is not None else Memory()
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        self.max_attempts = max_attempts

    # -- placeholders ----------------------------------------------------

    def _resolve_args(self, step: PlanStep,
                      last_output: Any) -> dict:
        """Fill in a step's placeholders from the previous step's output.

        - ``"$numbers_from_last_step"`` -> all numbers found in the last
          output, joined as an addition, e.g. ``"3000 + 4500 + 1200"``.
        - ``"$result_from_last_step"`` -> the last step's result, as a
          short sentence, e.g. ``"Total monthly costs: 10500"``.
        """
        args = dict(step.args)
        if args.get("expression") == NUMBERS_FROM_LAST_STEP:
            numbers = self._numbers_in_output(last_output)
            if not numbers:
                raise ValueError(
                    "no numbers found in the previous step's output "
                    "to add up.")
            args["expression"] = " + ".join(numbers)
        if args.get("text") == RESULT_FROM_LAST_STEP:
            result = self._result_in_output(last_output)
            if result is None:
                raise ValueError(
                    "no result in the previous step's output to save.")
            args["text"] = f"Total monthly costs: {result}"
        return args

    @staticmethod
    def _numbers_in_output(output: Any) -> list[str]:
        """All numbers in a tool output, as strings, in order.

        Text is collected from strings and from the ``"text"`` /
        ``"content"`` fields of dicts and lists. Plain numbers (line
        numbers, scores) are skipped, so a search hit's line number
        never ends up in a sum.
        """
        if output is None:
            return []
        texts = Agent._collect_text(output)
        numbers: list[str] = []
        for text in texts:
            numbers.extend(re.findall(r"\d+(?:\.\d+)?", text))
        return numbers

    @staticmethod
    def _collect_text(value: Any) -> list[str]:
        """Pull readable text out of a tool output, any shape."""
        if isinstance(value, str):
            return [value]
        if isinstance(value, dict):
            return [t for k, v in value.items()
                    if k not in ("line", "score", "file")
                    for t in Agent._collect_text(v)]
        if isinstance(value, (list, tuple)):
            return [t for item in value
                    for t in Agent._collect_text(item)]
        return []

    @staticmethod
    def _result_in_output(output: Any) -> Any:
        """The calculator-style ``result`` inside a tool output."""
        if isinstance(output, dict) and "result" in output:
            return output["result"]
        return None

    # -- the loop ----------------------------------------------------------

    def run(self, task: str,
            on_step: Callable[[StepTrace], None] | None = None,
            ) -> AgentResult:
        """Run one task through plan -> act -> check -> retry.

        ``on_step`` (Day 3) is called with each :class:`StepTrace`
        the moment that step finishes, so the web UI can stream the
        trace live instead of waiting for the whole task. A broken
        callback never changes the result.
        """
        the_plan = plan(task)
        trace: list[StepTrace] = []
        last_output: Any = None
        attempts_used = 0

        for attempt in range(1, self.max_attempts + 1):
            attempts_used = attempt
            step_index = 0
            failed = False
            while step_index < len(the_plan.steps):
                step = the_plan.steps[step_index]
                try:
                    args = self._resolve_args(step, last_output)
                except ValueError as exc:
                    result = ToolResult(success=False, error=str(exc))
                    args = dict(step.args)
                else:
                    result = self.registry.call(step.tool, **args)
                entry = StepTrace(
                    attempt=attempt, step_index=step_index,
                    tool=step.tool, args=args,
                    output=result.output, error=result.error,
                    passed=bool(result))
                trace.append(entry)
                if on_step is not None:
                    try:
                        on_step(entry)
                    except Exception:
                        pass  # a watcher must never break the agent
                if result.success:
                    last_output = result.output
                    step_index += 1
                else:
                    # Check failed: stop this attempt; the next attempt
                    # runs the whole plan again from the start.
                    failed = True
                    break
            if not failed:
                return self._finish(AgentResult(
                    task=task, success=True,
                    answer=self._make_answer(the_plan, last_output),
                    attempts_used=attempts_used, trace=trace))

        # All attempts used up — report the failure honestly.
        last_error = trace[-1].error if trace else "no steps ran"
        return self._finish(AgentResult(
            task=task, success=False,
            answer=(f"I could not finish this task after "
                    f"{self.max_attempts} attempts. Last problem: "
                    f"{last_error}"),
            attempts_used=attempts_used, trace=trace))

    def _finish(self, result: AgentResult) -> AgentResult:
        """Record the finished task in memory, then return it.

        A memory write must never crash the agent or change its
        answer, so failures here are swallowed.
        """
        try:
            self.memory.record_task(result.task, success=result.success,
                                    answer=result.answer,
                                    attempts=result.attempts_used)
        except Exception:
            pass
        return result

    @staticmethod
    def _make_answer(the_plan, last_output: Any) -> str:
        """Build the final answer from the last tool's real output."""
        if isinstance(last_output, dict) and "result" in last_output:
            return (f"Done. {last_output.get('expression', '')} = "
                    f"{last_output['result']}.")
        if isinstance(last_output, str) and last_output.startswith("Saved"):
            return f"Done. {last_output}"
        if isinstance(last_output, dict) and "notes" in last_output \
                and "tasks" in last_output:
            lines = [f"- Note: {n['text']}"
                     for n in last_output["notes"]]
            lines += [f"- Past task: {t['task']} "
                      f"({'SUCCESS' if t['success'] else 'FAILED'})"
                      for t in last_output["tasks"]]
            if not lines:
                return "Done. I do not remember anything about that yet."
            return "Done. Here is what I remember:\n" + "\n".join(lines)
        if isinstance(last_output, dict) and "tasks" in last_output:
            tasks = last_output["tasks"]
            if not tasks:
                return "Done. I have no past tasks in memory yet."
            lines = [f"- {t['task']} "
                      f"({'SUCCESS' if t['success'] else 'FAILED'}, "
                      f"{t['attempts']} attempt(s))"
                      for t in tasks]
            return "Done. Your past tasks:\n" + "\n".join(lines)
        if isinstance(last_output, dict) and "matches" in last_output:
            matches = last_output["matches"]
            if not matches:
                return (f"Done. I searched for "
                        f"'{last_output.get('query', '')}' but found "
                        f"nothing in the documents.")
            lines = [f"- {m['file']} (line {m['line']}): {m['text']}"
                     for m in matches]
            return ("Done. Here is what I found:\n" + "\n".join(lines))
        if isinstance(last_output, str):
            return f"Done. {last_output}"
        return "Done."


def _print_result(result: AgentResult) -> None:
    """Print a result and its trace in a readable way."""
    print(f"\nTask: {result.task}")
    print(f"Result: {'SUCCESS' if result.success else 'FAILED'} "
          f"after {result.attempts_used} attempt(s)")
    print(f"Answer: {result.answer}")
    print("\nTrace:")
    for entry in result.trace:
        mark = "PASS" if entry.passed else "FAIL"
        print(f"  [attempt {entry.attempt} step {entry.step_index}] "
              f"{entry.tool}({entry.args}) -> {mark}")
        if entry.output is not None:
            print(f"      output: {entry.output}")
        if entry.error:
            print(f"      error: {entry.error}")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point: ``python -m src.agent "your task"``."""
    args = argv if argv is not None else sys.argv[1:]
    if not args:
        print("Usage: python -m src.agent \"your task in plain English\"")
        print("Example: python -m src.agent "
              "\"Add up the monthly costs in notes and save the total\"")
        return 2
    task = " ".join(args)
    result = Agent().run(task)
    _print_result(result)
    return 0 if result.success else 1


if __name__ == "__main__":
    raise SystemExit(main())

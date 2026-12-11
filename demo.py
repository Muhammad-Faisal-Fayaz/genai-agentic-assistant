"""Demo for Day 1: run three sample tasks end to end, offline.

The demo first resets ``data/notes.md`` from ``data/notes.template.md``
so it gives the same result every time you run it.

Run from the project root::

    python demo.py
"""

import shutil

from src import config
from src.agent import Agent


TASKS = [
    # Task 1 — read the notes, add the costs, save the total.
    "Add up the monthly costs in notes and save the total",
    # Task 2 — search the documents, then calculate with the numbers
    # from the task itself.
    "Search the guide for the laptop price",
    # Task 3 — a plain calculation.
    "Add 25000 and 500",
]


def main() -> int:
    shutil.copyfile(config.DATA_DIR / "notes.template.md",
                    config.NOTES_FILE)
    agent = Agent()
    for task in TASKS:
        result = agent.run(task)
        print("=" * 60)
        print(f"Task: {task}")
        print(f"Result: {'SUCCESS' if result.success else 'FAILED'} "
              f"after {result.attempts_used} attempt(s)")
        print(f"Answer: {result.answer}")
        print("Trace:")
        for entry in result.trace:
            mark = "PASS" if entry.passed else "FAIL"
            print(f"  [attempt {entry.attempt} step {entry.step_index}] "
                  f"{entry.tool}({entry.args}) -> {mark}")
    print("=" * 60)
    print("\nNotes file now contains:")
    print(config.NOTES_FILE.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

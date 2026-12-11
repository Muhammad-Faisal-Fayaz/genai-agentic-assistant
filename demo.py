"""Demo: sample tasks end to end, offline (Day 1 + Day 2).

Day 1 part: three tasks through the plan -> act -> check -> retry
loop. Day 2 part: memory across runs (a fresh Python subprocess
recalls what this process remembered) and an MCP tool call through
the same handlers an MCP client would use.

The demo first resets ``data/notes.md`` from
``data/notes.template.md`` and clears ``data/memory.json``, so it
gives the same result every time you run it.

Run from the project root::

    python demo.py
"""

import json
import shutil
import subprocess
import sys

from src import config
from src.agent import Agent
from src.mcp_server import AgentTools
from src.memory import Memory


TASKS = [
    # Task 1 — read the notes, add the costs, save the total.
    "Add up the monthly costs in notes and save the total",
    # Task 2 — TF-IDF search the documents (Day 2 ranking).
    "Search the guide for the laptop price",
    # Task 3 — a plain calculation.
    "Add 25000 and 500",
    # Task 4 — remember a fact in persistent memory (Day 2).
    "Remember that my laptop budget is 85000 PKR",
]


def _show(result) -> None:
    print("=" * 60)
    print(f"Task: {result.task}")
    print(f"Result: {'SUCCESS' if result.success else 'FAILED'} "
          f"after {result.attempts_used} attempt(s)")
    print(f"Answer: {result.answer}")
    print("Trace:")
    for entry in result.trace:
        mark = "PASS" if entry.passed else "FAIL"
        print(f"  [attempt {entry.attempt} step {entry.step_index}] "
              f"{entry.tool}({entry.args}) -> {mark}")


def main() -> int:
    shutil.copyfile(config.DATA_DIR / "notes.template.md",
                    config.NOTES_FILE)
    Memory().clear()
    agent = Agent()
    for task in TASKS:
        _show(agent.run(task))

    # Day 2 memory: a brand-new Python process — a separate run —
    # recalls the fact and the past tasks from data/memory.json.
    print("=" * 60)
    print("Memory across runs: asking a fresh process what it "
          "remembers about 'laptop'...")
    code = (
        "from src.memory import Memory;"
        "found = Memory().recall('laptop');"
        "print('Notes:', [n['text'] for n in found['notes']]);"
        "print('Past tasks:', [t['task'] for t in found['tasks']])"
    )
    out = subprocess.run([sys.executable, "-c", code],
                         cwd=config.PROJECT_ROOT,
                         capture_output=True, text=True, timeout=30)
    print(out.stdout.strip() or out.stderr.strip())

    # Day 2 MCP: call the tools exactly as an MCP client would
    # (through the AgentTools handlers behind src/mcp_server.py).
    print("=" * 60)
    print("MCP tools (what Claude / Cursor would see):")
    mcp_tools = AgentTools()
    print(json.dumps(mcp_tools.list_tools(), indent=2))
    print("MCP call calculator('3000 + 4500 + 1200') ->",
          mcp_tools.calculator("3000 + 4500 + 1200"))
    print("MCP call search('laptop price') ->",
          json.dumps(mcp_tools.search("laptop price"), indent=2))

    print("=" * 60)
    print("\nNotes file now contains:")
    print(config.NOTES_FILE.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

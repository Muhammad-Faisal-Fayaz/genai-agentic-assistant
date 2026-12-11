# Day 1 — Agent loop + tool registry

## What Day 1 adds

The core of the whole project: an agent that can **plan a task, act
with tools, check each result, and retry when something fails** — plus
the four tools it acts with. Everything runs offline, with no API key.

| File | What it does |
| --- | --- |
| `src/config.py` | Paths, `MAX_ATTEMPTS = 3`, `MAX_STEPS = 10`, model stub name |
| `src/tools.py` | `ToolRegistry` + 4 built-in tools |
| `src/planner.py` | Rule-based planner: task string → ordered tool calls |
| `src/agent.py` | The plan → act → check → retry loop + trace + CLI |
| `demo.py` | Three sample tasks that run end to end |
| `data/notes.template.md`, `data/guide.md` | Sample data the demo uses |
| `tests/` | 35 tests, all passing |

## How the loop works, step by step

Say you give the agent this task:

> "Add up the monthly costs in notes and save the total"

**1. Plan.** The planner reads the task and looks for keywords:
"notes" → read the notes; "add up" → calculate; "save" → write to
notes. It produces this plan:

```
1. notes(action="read")            — read the notes file
2. calculator(expression=...)      — add the numbers from the notes
3. notes(action="write", ...)      — save the total
```

The calculator has no numbers yet — the numbers live in the notes,
which the agent has not read. So the planner writes a placeholder,
`"$numbers_from_last_step"`, and the agent fills it in at run time
from the previous step's output. The same trick saves the result:
`"$result_from_last_step"`.

**2. Act.** The agent calls each tool in order through the registry.

**3. Check.** After every call it looks at the tool's result. Every
tool returns `success=True/False` plus an output or an error message.
`success=False` means the step did not pass.

**4. Retry.** If a step fails, the agent runs the whole plan again
from the start, up to 3 attempts in total. If it still fails, it
stops and says so honestly — it never invents an answer.

**5. Trace.** Every step is recorded: attempt number, tool, arguments,
output or error, and PASS/FAIL. The final answer is built only from
real tool output.

## The four tools

| Tool | What it does | Safety |
| --- | --- | --- |
| `calculator` | Evaluates a maths expression, e.g. `"3000 + 4500"` | Only numbers and `+ - * / % **` are allowed — no `eval()`, so an expression can never run code |
| `search` | Keyword search over the `.md` / `.txt` files in `data/` | Returns file, line number, text and a score |
| `notes` | `action="read"` returns the notes file; `action="write"` appends one line | Writes only to `data/notes.md` |
| `file_reader` | Reads a text file | Only inside `data/` — paths like `../README.md` are refused |

## How to run it

```bash
# From the project root. Create the venv once:
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# Run the demo (three sample tasks):
.venv/bin/python demo.py

# Or give the agent your own task:
.venv/bin/python -m src.agent "Add up the monthly costs in notes and save the total"
.venv/bin/python -m src.agent "Search the guide for the laptop price"
.venv/bin/python -m src.agent "Add 25000 and 500"

# Run the tests:
.venv/bin/python -m pytest tests/ -q
```

## Demo output

```
Task: Add up the monthly costs in notes and save the total
Result: SUCCESS after 1 attempt(s)
Answer: Done. Saved to notes: Total monthly costs: 18700
Trace:
  [attempt 1 step 0] notes({'action': 'read'}) -> PASS
  [attempt 1 step 1] calculator({'expression': '3000 + 4500 + 1200 + 2000 + 8000'}) -> PASS
  [attempt 1 step 2] notes({'action': 'write', 'text': 'Total monthly costs: 18700'}) -> PASS
```

The demo resets `data/notes.md` from `data/notes.template.md` first,
so it gives the same result every time.

## Tests

35 tests, all passing (`pytest tests/ -q` → `35 passed`):

- **Tools (20):** register / list / call, unknown tool, bad arguments,
  a tool that raises, calculator maths + rejected code + divide by
  zero, search hits and misses, notes write/read, file reader sandbox
  (paths outside `data/` refused).
- **Planner (8):** notes-total plan, calculation with numbers, search,
  file read, plain save, fallback, determinism, empty task rejected.
- **Agent (7):** first-try success, notes task end to end, search end
  to end, retry after a first failure then success, honest failure
  after 3 attempts, bad settings rejected.

## What Day 1 does not do yet

- No LLM: the planner is rule-based, so it only understands the
  keywords in `src/planner.py`. A real model comes later.
- No memory between runs (Day 2).
- No web UI (Day 3) and no deploy (Day 4).

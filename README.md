# GenAI Agentic Assistant

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-35%20passed-brightgreen.svg)](#testing)
[![Status](https://img.shields.io/badge/status-Day%201%20of%204-yellow.svg)](#roadmap)

An **agentic AI assistant** — **Project 2 of the Generative AI series**.
You give it a task in plain English. It plans the steps, uses tools to
act on them, checks each result, and tries again if a step fails. Then
it shows you a step-by-step trace of everything it did.

It builds on [Project 1](https://github.com/Muhammad-Faisal-Fayaz/genai-rag-mcp-assistant)
(DocuAsk): Project 1 could *answer questions* from your documents;
Project 2 can *do things* with tools.

No API key is needed: the planner is rule-based and every tool runs
fully offline.

---

## Table of Contents

- [Why this project?](#why-this-project)
- [How it works](#how-it-works)
- [Quickstart](#quickstart)
- [Example output](#example-output)
- [The tools](#the-tools)
- [Project structure](#project-structure)
- [Testing](#testing)
- [Roadmap](#roadmap)
- [License](#license)

---

## Why this project?

A chatbot only talks. An **agent** acts: it breaks a task into steps,
calls tools, looks at what came back, and fixes its own mistakes. That
plan → act → check → retry loop is the core idea behind agentic AI,
and this project builds it from scratch in simple, readable Python.

## How it works

```
Task: "Add up the monthly costs in notes and save the total"

  Plan    notes(read) → calculator(add) → notes(write)
  Act     the agent calls each tool in order
  Check   every tool returns success=True/False — a failure stops the attempt
  Retry   on failure, the whole plan runs again (max 3 attempts)
  Trace   every step is recorded: tool, arguments, output, PASS/FAIL
```

If all 3 attempts fail, the agent says so honestly instead of
inventing an answer. See [docs/DAY1.md](docs/DAY1.md) for the full
step-by-step explanation.

## Quickstart

```bash
# 1. Create the virtual environment (once) and install the one dependency:
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. Run the demo — three sample tasks, end to end, offline:
.venv/bin/python demo.py

# 3. Or give the agent your own task:
.venv/bin/python -m src.agent "Add up the monthly costs in notes and save the total"
.venv/bin/python -m src.agent "Search the guide for the laptop price"
.venv/bin/python -m src.agent "Add 25000 and 500"
```

## Example output

```
Task: Add up the monthly costs in notes and save the total
Result: SUCCESS after 1 attempt(s)
Answer: Done. Saved to notes: Total monthly costs: 18700
Trace:
  [attempt 1 step 0] notes({'action': 'read'}) -> PASS
  [attempt 1 step 1] calculator({'expression': '3000 + 4500 + 1200 + 2000 + 8000'}) -> PASS
  [attempt 1 step 2] notes({'action': 'write', 'text': 'Total monthly costs: 18700'}) -> PASS
```

## The tools

| Tool | What it does |
| --- | --- |
| `calculator` | Evaluates a maths expression (`"3000 + 4500"`). Only plain maths is allowed — no `eval()`, so it can never run code. |
| `search` | Keyword search over the documents in `data/`, returning file, line and score. |
| `notes` | Reads the notes file, or appends one line to it. |
| `file_reader` | Reads a text file — only inside `data/` (paths escaping it are refused). |

New tools can be added with one line: `registry.register(name, description, function)`.

## Project structure

```
genai-agentic-assistant/
├── src/
│   ├── agent.py      # plan -> act -> check -> retry loop + trace + CLI
│   ├── planner.py    # rule-based planner (no LLM, no API key)
│   ├── tools.py      # ToolRegistry + 4 built-in offline tools
│   └── config.py     # paths, MAX_ATTEMPTS=3, MAX_STEPS=10
├── tests/            # pytest: tools, planner, agent loop
├── docs/
│   ├── PLAN.md       # the 4-day plan
│   └── DAY1.md       # what Day 1 adds + how the loop works
├── data/
│   ├── notes.template.md   # monthly costs (the demo resets notes from this)
│   └── guide.md            # sample document for search
├── demo.py           # three sample tasks, end to end
└── requirements.txt  # pytest only — everything else is the standard library
```

## Testing

```bash
.venv/bin/python -m pytest tests/ -q
# 35 passed
```

Tests cover the registry (register, call, unknown tool, bad input),
the planner (notes-total, calculation, search, file read, fallback),
and the agent loop end to end — including a task that fails on the
first try and succeeds on retry, and a task that fails after 3
attempts and reports the failure honestly.

## Roadmap

- **Day 1 — Agent loop + tool registry** ✅ (today)
- **Day 2 — MCP tools + memory:** expose the tools through an MCP
  server, remember notes and past tasks, DocuAsk-style retrieval
- **Day 3 — Web UI:** type a task and watch each step live
- **Day 4 — Tests, evals and deploy:** golden-task evals, Vercel
  deploy like DocuAsk

## License

MIT — see [LICENSE](LICENSE).

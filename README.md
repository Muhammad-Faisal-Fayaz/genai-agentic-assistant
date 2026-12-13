# GenAI Agentic Assistant

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-76%20passed-brightgreen.svg)](#testing)
[![Status](https://img.shields.io/badge/status-Day%203%20of%204-yellow.svg)](#roadmap)

An **agentic AI assistant** — **Project 2 of the Generative AI series**.
You give it a task in plain English. It plans the steps, uses tools to
act on them, checks each result, and tries again if a step fails. Then
it shows you a step-by-step trace of everything it did.

It builds on [Project 1](https://github.com/Muhammad-Faisal-Fayaz/genai-rag-mcp-assistant)
(DocuAsk): Project 1 could *answer questions* from your documents;
Project 2 can *do things* with tools.

No API key is needed: the planner is rule-based and every tool runs
fully offline. Since Day 2 the agent also **remembers notes and past
tasks between runs**, its search ranks with **TF-IDF**, and its tools
are exposed through an **MCP server** so Claude / Cursor can call
them. Since Day 3 it has a **web UI** where you type a task and
watch each step appear live.

---

## Table of Contents

- [Why this project?](#why-this-project)
- [How it works](#how-it-works)
- [Quickstart](#quickstart)
- [Example output](#example-output)
- [The tools](#the-tools)
- [Memory and MCP (Day 2)](#memory-and-mcp-day-2)
- [Web UI (Day 3)](#web-ui-day-3)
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
inventing an answer. See [docs/DAY1.md](docs/DAY1.md) for the loop,
[docs/DAY2.md](docs/DAY2.md) for MCP, memory and TF-IDF search, and
[docs/DAY3.md](docs/DAY3.md) for the web UI.

## Quickstart

```bash
# 1. Create the virtual environment (once) and install the one dependency:
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. Run the web UI, then open http://127.0.0.1:8000 :
.venv/bin/python -m src.web_ui

# Or run the demo — sample tasks, memory across runs, MCP calls:
.venv/bin/python demo.py

# 3. Or give the agent your own task:
.venv/bin/python -m src.agent "Add up the monthly costs in notes and save the total"
.venv/bin/python -m src.agent "Search the guide for the laptop price"
.venv/bin/python -m src.agent "Add 25000 and 500"
.venv/bin/python -m src.agent "Remember that my laptop budget is 85000 PKR"
.venv/bin/python -m src.agent "What do you remember about laptop?"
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
| `search` | TF-IDF search over the documents in `data/`, returning file, line and a 0–1 relevance score. Rare matching words outrank common ones. |
| `memory` | Persistent memory across runs: `remember` a fact, `recall` notes/past tasks, list `past_tasks`. Stored in `data/memory.json` (gitignored). |
| `notes` | Reads the notes file, or appends one line to it. |
| `file_reader` | Reads a text file — only inside `data/` (paths escaping it are refused). |

New tools can be added with one line: `registry.register(name, description, function)`.

## Memory and MCP (Day 2)

**Memory.** Every finished task is recorded in `data/memory.json`,
and facts you ask the agent to remember are saved there too — so a
later run can answer "What do you remember about laptop?" or "What
past tasks do you remember?". The demo proves it by asking a fresh
Python process, which only has the file on disk.

**MCP server.** The same tools are exposed through the Model Context
Protocol (official `mcp` SDK, stdio — the pattern from Project 1),
so Claude Desktop / Cursor can call them:

```bash
.venv/bin/python -m src.mcp_server
```

Point your MCP client at it with `mcp_config.example.json` (adjust
the paths). Clients see `calculator`, `search`, `notes`,
`file_reader`, `memory` and `list-tools`. Nothing is reimplemented
for MCP — the same registry tools run, with the same safety rules.

**Search.** Ranking is TF-IDF cosine similarity (standard library
only). Honestly: that is word matching, not embeddings — Project 1
(DocuAsk) is the embeddings + ChromaDB one.

## Web UI (Day 3)

```bash
.venv/bin/python -m src.web_ui   # http://127.0.0.1:8000
```

A dark, product-style page (standard library only — no Flask, no
build step): type a task or tap an example, and the trace grows
step by step while the agent works. The live updates are
Server-Sent Events — the server runs the agent with an `on_step`
callback and pushes each finished step to the page the moment it
happens. It binds to localhost by default and the `PORT`
environment variable overrides the port. See
[docs/DAY3.md](docs/DAY3.md).

## Project structure

```
genai-agentic-assistant/
├── src/
│   ├── agent.py      # plan -> act -> check -> retry loop + trace + CLI
│   ├── planner.py    # rule-based planner (no LLM, no API key)
│   ├── tools.py      # ToolRegistry + 5 built-in offline tools
│   ├── memory.py     # persistent notes + past tasks (data/memory.json)
│   ├── retrieval.py  # TF-IDF ranking over data/ documents
│   ├── mcp_server.py # MCP server exposing the tools (stdio)
│   ├── web_ui.py     # Day 3 web UI + live SSE trace (stdlib only)
│   └── config.py     # paths, MAX_ATTEMPTS=3, MAX_STEPS=10
├── tests/            # pytest: tools, planner, agent, memory, retrieval, MCP, web UI
├── docs/
│   ├── PLAN.md       # the 4-day plan
│   ├── DAY1.md       # agent loop + tool registry
│   ├── DAY2.md       # MCP tools + memory + TF-IDF search
│   └── DAY3.md       # web UI + live trace
├── data/
│   ├── notes.template.md    # monthly costs (the demo resets notes from this)
│   ├── memory.template.json # shape of the memory file (real one is gitignored)
│   └── guide.md             # sample document for search
├── demo.py                  # tasks + memory across runs + MCP calls
├── mcp_config.example.json  # MCP client config example
└── requirements.txt         # pytest + mcp; the core is standard library
```

## Testing

```bash
.venv/bin/python -m pytest tests/ -q
# 76 passed
```

Tests cover the registry (register, call, unknown tool, bad input),
the planner (notes-total, calculation, search, file read, memory,
fallback), the agent loop end to end — including retry after a
first failure and honest failure after 3 attempts — plus Day 2:
memory surviving a fresh instance, agent and subprocess; TF-IDF
ranking (rare words outrank common ones); a real MCP protocol
round-trip (list tools, call a tool, unknown tool is an error); and
Day 3: the web page, its JSON endpoints, the live SSE trace over a
real socket, and the `on_step` callback.

## Roadmap

- **Day 1 — Agent loop + tool registry** ✅
- **Day 2 — MCP tools + memory** ✅: tools exposed through an
  MCP server, notes/past tasks remembered across runs, TF-IDF search
- **Day 3 — Web UI** ✅ (today): type a task and watch each step
  appear live in the trace (Server-Sent Events, standard library)
- **Day 4 — Tests, evals and deploy:** golden-task evals, Vercel
  deploy like DocuAsk

## License

MIT — see [LICENSE](LICENSE).

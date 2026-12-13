# 4-day plan — genai-agentic-assistant

Project 2 of the Generative AI series. One day per step, on a 3–4 day
cycle. It builds on Project 1 (genai-rag-mcp-assistant / DocuAsk):
Project 1 could *answer questions* from your documents; Project 2 can
*do things* — it plans a task, uses tools to act on it, checks the
result, and tries again if it fails.

## Goal

An agentic AI assistant you give a task in plain English. It plans the
steps, calls tools (calculator, search, notes, file reader), checks
each result, retries up to 3 times when a step fails, and shows you a
step-by-step trace of everything it did — or tells you honestly when
it could not finish.

## Tech stack

Python 3.10+, standard library only for the core (no heavy
dependencies, no API key). `pytest` for tests. Later days add an MCP
server (reusing Project 1's approach) and a small web UI deployed on
Vercel like DocuAsk.

## Day by day

### Day 1 — Agent loop + tool registry ✅
- `src/config.py` — paths, `MAX_ATTEMPTS = 3`, `MAX_STEPS = 10`
- `src/tools.py` — `ToolRegistry` (register / call / list) plus four
  built-in tools that work fully offline: calculator, keyword search,
  notes (read/write), sandboxed file reader
- `src/planner.py` — small deterministic rule-based planner, no LLM
- `src/agent.py` — the plan → act → check → retry loop, with a
  step-by-step trace and honest failure reporting
- Tests for the registry, the planner and the agent loop (35 tests)
- Demo: three sample tasks that run end to end offline
  (`python demo.py`)

### Day 2 — MCP tools + memory ✅
- Expose the tools through an MCP server, reusing Project 1's
  `mcp_server.py` pattern, so Claude / Cursor can call the agent's
  tools — done: `src/mcp_server.py` + `mcp_config.example.json`
- Memory: the agent remembers notes and past tasks across runs —
  done: `src/memory.py`, JSON in `data/memory.json` (gitignored)
- Better search over the same `data/` documents — done as TF-IDF
  ranking (`src/retrieval.py`), standard library only. Honestly not
  embeddings + ChromaDB: Project 1 already does that, and TF-IDF
  keeps this project light and offline. See `docs/DAY2.md`.

### Day 3 — Web UI ✅ (today)
- A small web page: type a task, watch each step appear live in the
  trace as the agent works, see the final answer — done:
  `src/web_ui.py`, Server-Sent Events fed by an `on_step` callback
  in the agent loop, standard library only
- Same company-style product UI as DocuAsk — done: dark page with
  example-task chips and a tools panel. See `docs/DAY3.md`.

### Day 4 — Tests, evals and deploy
- More tests and a small eval set (golden tasks with expected
  answers), like Project 1's `evals/`
- Deploy the UI on Vercel, like DocuAsk
- Final README and retrospective

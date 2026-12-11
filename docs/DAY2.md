# Day 2 — MCP tools + memory

## What Day 2 adds

Three things: the agent's tools are now **callable by other AI apps**
through MCP, the agent **remembers notes and past tasks between
runs**, and search ranks results with **TF-IDF** instead of plain
keyword counting. Still offline, still no API key.

| File | What it does |
| --- | --- |
| `src/mcp_server.py` | MCP server (official `mcp` SDK, stdio) exposing the tools |
| `mcp_config.example.json` | Example config for Claude / Cursor |
| `src/memory.py` | Persistent memory: notes + past tasks in `data/memory.json` |
| `src/retrieval.py` | TF-IDF ranking over the documents in `data/` |
| `src/tools.py` | Search upgraded to TF-IDF; new fifth tool, `memory` |
| `src/planner.py` | Understands "remember …", "what do you remember …", "past tasks" |
| `src/agent.py` | Records every finished task in memory |
| `data/memory.template.json` | The shape of the memory file (the real file is gitignored) |
| `tests/` | 64 tests, all passing (35 from Day 1 + 29 new) |

## 1. MCP tools

MCP (Model Context Protocol) is how AI apps like Claude Desktop and
Cursor call external tools. Day 2 reuses Project 1's MCP pattern: the
official `mcp` Python SDK over stdio, a plain handler class
(`AgentTools`) that tests can call directly, and JSON results.

An MCP client sees six tools — the same five registry tools the agent
itself uses, plus `list-tools`:

| MCP tool | What it does |
| --- | --- |
| `calculator` | Safe maths, e.g. `"3000 + 4500"` (no `eval()`) |
| `search` | TF-IDF search over `data/`, best lines first |
| `notes` | Read or append `data/notes.md` |
| `file_reader` | Read a text file — only inside `data/` |
| `memory` | `remember` / `recall` / `past_tasks` across runs |
| `list-tools` | The tools with their descriptions |

Nothing is reimplemented for MCP: each MCP tool calls the same
registry tool the agent loop calls, so the safety rules (calculator
rejects code, file reader refuses paths outside `data/`) apply to
MCP clients too. A failed tool comes back as an MCP tool error with
the tool's own message.

Run it, and point your MCP client at it with
`mcp_config.example.json` (adjust the paths to your checkout):

```bash
.venv/bin/python -m src.mcp_server
```

## 2. Memory across runs

Day 1's agent forgot everything when the process ended. Now
`src/memory.py` keeps two lists in `data/memory.json`:

- **Notes** — facts you ask it to remember:
  `"Remember that my laptop budget is 85000 PKR"`.
- **Past tasks** — every task the agent ran, with success/failure,
  the answer, and how many attempts it took. The agent records these
  automatically.

Ask later — in a completely new run — and it answers from the file:

```bash
.venv/bin/python -m src.agent "Remember that my laptop budget is 85000 PKR"
.venv/bin/python -m src.agent "What do you remember about laptop?"
.venv/bin/python -m src.agent "What past tasks do you remember?"
```

The memory file is local working data (gitignored, like
`data/notes.md`); `data/memory.template.json` shows its shape.
Writes are atomic (temp file + rename), so a crash cannot leave a
half-written memory. A missing or damaged file simply means "empty
memory" — the agent never crashes because of it.

## 3. Better search: TF-IDF

Day 1 counted how many query words a line contained, so a line full
of common words could outrank the line that answers the question.
Day 2 ranks with TF-IDF, step by step:

1. **TF** — a word repeated in one line matters more for that line.
2. **IDF** — a word in *every* line ("the") counts for almost zero;
   a rare word ("laptop") counts a lot.
3. Each line and the query become small TF-IDF vectors; the score is
   their **cosine similarity** (0 = no overlap, 1 = same words).

Honest scope: this is TF-IDF, **not** embeddings or ChromaDB.
Project 1 (DocuAsk) already does embeddings + ChromaDB. Here the
point is a real ranking that runs anywhere with the standard library
only — no model download, no heavy dependency. Headings are skipped
(they are titles, not content), and `data/notes.md` is still never
searched.

## How to run it

```bash
# From the project root (venv from Day 1; requirements now add `mcp`):
.venv/bin/pip install -r requirements.txt

# Demo: Day 1 tasks + memory across a fresh process + MCP calls:
.venv/bin/python demo.py

# MCP server for Claude / Cursor:
.venv/bin/python -m src.mcp_server

# Tests:
.venv/bin/python -m pytest tests/ -q
```

## Demo output (Day 2 part)

```
Task: Remember that my laptop budget is 85000 PKR
Result: SUCCESS after 1 attempt(s)
Answer: Done. Remembered: my laptop budget is 85000 PKR
Trace:
  [attempt 1 step 0] memory({'action': 'remember', 'text': 'my laptop budget is 85000 PKR'}) -> PASS
============================================================
Memory across runs: asking a fresh process what it remembers about 'laptop'...
Notes: ['my laptop budget is 85000 PKR']
Past tasks: ['Remember that my laptop budget is 85000 PKR', 'Search the guide for the laptop price']
============================================================
MCP call calculator('3000 + 4500 + 1200') -> {'expression': '3000 + 4500 + 1200', 'result': 8700}
MCP call search('laptop price') -> {
  "query": "laptop price",
  "matches": [
    {
      "file": "guide.md",
      "line": 3,
      "text": "A laptop costs 85000 PKR in the campus shop.",
      "score": 0.452
    }
  ]
}
```

The fresh-process line is the proof: that Python process never saw
the earlier tasks — it only read `data/memory.json` from disk.

## Tests

64 tests, all passing (`pytest tests/ -q` → `64 passed`):

- **Day 1 (35):** unchanged, still passing.
- **Memory (12):** remember/read back, fresh instance, fresh agent,
  fresh *subprocess*, past tasks newest-first, recall matching,
  damaged file, planner intents, the memory tool.
- **Retrieval (8):** rare word outranks common words, scores in
  0–1 and sorted, no overlap = empty (never invented), notes file
  excluded, top_k, stopword-only query rejected.
- **MCP server (9):** handlers for list/calculator/search/memory,
  handler errors, and a real MCP protocol round-trip over in-memory
  streams — list tools, call calculator, remember + recall across
  calls, unknown tool is an error.

## What Day 2 does not do yet

- No LLM: the planner is still rule-based.
- Search is TF-IDF, not embeddings — it matches words, not meaning.
- No web UI (Day 3) and no deploy (Day 4).

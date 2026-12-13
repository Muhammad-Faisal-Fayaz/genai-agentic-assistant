# Day 3 — Web UI with a live trace

Day 1 built the agent loop, Day 2 gave it MCP tools and memory.
Day 3 puts a face on it: a small product-style web page where you
type a task and watch each step appear **live** as the agent plans,
acts, checks, and retries.

## Run it

```bash
.venv/bin/python -m src.web_ui
# open http://127.0.0.1:8000
```

No new dependency and no build step: the page and the server are
both in `src/web_ui.py`, using only the Python standard library
(`http.server`). The `PORT` environment variable overrides the
port, which is how most hosts (Day 4's deploy) assign one.

## How the live trace works

1. You submit a task. The page opens a **Server-Sent Events**
   stream: `GET /api/run?task=...`.
2. The server runs the agent with a new `on_step` callback
   (`Agent.run(task, on_step=...)`). Every time a step finishes,
   the callback pushes one `step` event down the stream.
3. The page appends each step to the trace the moment it arrives —
   tool name, arguments, output, PASS/FAIL — then shows the final
   answer from the closing `done` event.

A 0.35-second pause between steps keeps the trace readable; the
tools themselves finish almost instantly. The pause is pacing for
humans, not the agent thinking.

## Endpoints

| Route | What it returns |
| --- | --- |
| `GET /` | the page (task form, example chips, live trace, tools) |
| `GET /api/health` | `{"status": "ok", "day": 3, ...}` |
| `GET /api/tools` | the five tools the agent can call |
| `GET /api/run?task=...` | SSE stream: `start`, `step`…, `done` |

## Safety notes

- Binds to `127.0.0.1` by default — your machine only.
- Task text is capped at 500 characters; empty tasks get a 400.
- The page inserts every value with `textContent`, never
  `innerHTML`, so a task or tool output containing markup is shown
  as text, not run as HTML.
- A broken `on_step` watcher can never break the agent: callback
  errors are swallowed inside the loop (and tested).

## Tests

`tests/test_web_ui.py` (12 tests) covers the page, the JSON
endpoints, the SSE stream end to end over a real socket on an
ephemeral port, the 400 cases, and the `on_step` callback —
including that a crashing callback leaves the result untouched.

## Honest limits

- This is a local UI for now; Day 4 deploys it (Vercel, like
  DocuAsk) with evals and the final README.
- The planner is still the rule-based one from Day 1 — the example
  chips show the kinds of tasks it understands.

"""Day 3 — the web UI: type a task, watch each step live.

A small product-style page (the same dark style as DocuAsk) served by
the Python standard library only — no Flask, no build step, no API
key. Run it from the project root::

    python -m src.web_ui            # http://127.0.0.1:8000

How the live trace works: the page opens a Server-Sent Events stream
(``GET /api/run?task=...``). The server runs the agent with an
``on_step`` callback, and every finished step is pushed to the page
the moment it happens, so the trace grows step by step while the
agent works. A short pause between steps keeps the trace readable —
the tools themselves finish almost instantly.

Endpoints:

- ``GET /``           the page
- ``GET /api/health`` ``{"status": "ok", ...}``
- ``GET /api/tools``  the tools the agent can call
- ``GET /api/run``    SSE stream: ``step`` events, then one ``done``

Safety: the server binds to localhost by default, task text is
length-capped, and the page inserts every value with ``textContent``
(never ``innerHTML``), so a task or tool output cannot inject markup.
"""

from __future__ import annotations

import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from src import config
from src.agent import Agent, StepTrace
from src.tools import default_registry

MAX_TASK_CHARS = 500
# Pause between streamed steps so a human can follow the trace.
STEP_DELAY_SECONDS = 0.35

EXAMPLE_TASKS = [
    "Add up the monthly costs in notes and save the total",
    "Search the guide for the laptop price",
    "Add 25000 and 500",
    "Remember that my laptop budget is 85000 PKR",
    "What do you remember about laptop?",
]


def sse_event(event: str, data: dict) -> bytes:
    """One Server-Sent Events frame, e.g. ``event: step\\ndata: {...}``."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n".encode("utf-8")


def run_task_stream(task: str, send, delay: float = STEP_DELAY_SECONDS):
    """Run one task, calling ``send(bytes)`` for each SSE frame.

    Kept separate from the HTTP handler so tests can drive it with a
    list's ``append`` instead of a socket. Returns the AgentResult.
    """
    send(sse_event("start", {"task": task}))

    def on_step(entry: StepTrace) -> None:
        send(sse_event("step", entry.as_dict()))
        if delay:
            time.sleep(delay)

    result = Agent().run(task, on_step=on_step)
    send(sse_event("done", result.as_dict()))
    return result


class WebUIHandler(BaseHTTPRequestHandler):
    """Routes for the page, health, tools and the live run stream."""

    server_version = "AgenticAssistant/3.0"

    # -- helpers -----------------------------------------------------

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, data: dict) -> None:
        self._send(status, json.dumps(data).encode("utf-8"),
                   "application/json; charset=utf-8")

    def log_message(self, format, *args):  # keep the console quiet
        pass

    # -- routes ------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802 (http.server naming)
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self._send(200, PAGE_HTML.encode("utf-8"),
                       "text/html; charset=utf-8")
        elif parsed.path == "/api/health":
            self._send_json(200, {"status": "ok", "day": 3,
                                  "model": config.MODEL})
        elif parsed.path == "/api/tools":
            self._send_json(200,
                            {"tools": default_registry().list_tools()})
        elif parsed.path == "/api/run":
            self._run_stream(parse_qs(parsed.query))
        else:
            self._send_json(404, {"error": "not found"})

    def _run_stream(self, query: dict) -> None:
        task = (query.get("task") or [""])[0].strip()
        if not task:
            self._send_json(400, {"error": "give me a task, e.g. "
                                           "/api/run?task=Add+2+and+3"})
            return
        if len(task) > MAX_TASK_CHARS:
            self._send_json(400, {"error": f"task is too long "
                                           f"(max {MAX_TASK_CHARS} "
                                           f"characters)"})
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()

        def send(frame: bytes) -> None:
            self.wfile.write(frame)
            self.wfile.flush()

        try:
            run_task_stream(task, send)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the visitor closed the page mid-run; nothing to fix


def make_server(host: str | None = None,
                port: int | None = None) -> ThreadingHTTPServer:
    """Build the server (tests pass port=0 for a free ephemeral port)."""
    return ThreadingHTTPServer(
        (host or config.WEB_HOST,
         config.WEB_PORT if port is None else port),
        WebUIHandler)


def main() -> int:
    """CLI entry point: ``python -m src.web_ui`` (PORT env overrides)."""
    port = int(os.environ.get("PORT", config.WEB_PORT))
    server = make_server(port=port)
    print(f"GenAI Agentic Assistant — Day 3 web UI")
    print(f"Open http://{config.WEB_HOST}:{port} in your browser "
          f"(Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    return 0


PAGE_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GenAI Agentic Assistant — give it a task, watch it work</title>
<style>
  :root { --bg:#0b0f17; --panel:#121826; --line:#232c42; --text:#e8ecf6;
          --muted:#9aa7c2; --accent:#5b8cff; --ok:#34d399; --bad:#f87171; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--text);
         font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; }
  header { padding:20px 24px; border-bottom:1px solid var(--line);
           display:flex; justify-content:space-between; align-items:center; }
  .brand { font-weight:700; letter-spacing:.02em; }
  .brand span { color:var(--accent); }
  .badge { color:var(--muted); font-size:13px; border:1px solid var(--line);
           padding:4px 10px; border-radius:999px; }
  main { max-width:860px; margin:0 auto; padding:40px 20px 64px; }
  h1 { font-size:34px; line-height:1.15; margin:0 0 10px; }
  .sub { color:var(--muted); margin:0 0 28px; line-height:1.55; }
  form { display:flex; gap:10px; }
  input { flex:1; background:var(--panel); border:1px solid var(--line);
          color:var(--text); border-radius:12px; padding:14px 16px;
          font-size:16px; outline:none; }
  input:focus { border-color:var(--accent); }
  button { background:var(--accent); color:#fff; border:0; cursor:pointer;
           border-radius:12px; padding:14px 22px; font-size:16px;
           font-weight:600; }
  button:disabled { opacity:.55; cursor:wait; }
  .chips { display:flex; flex-wrap:wrap; gap:8px; margin:14px 0 30px; }
  .chip { background:transparent; border:1px solid var(--line);
          color:var(--muted); padding:7px 12px; border-radius:999px;
          font-size:13px; font-weight:400; }
  .chip:hover { color:var(--text); border-color:var(--accent); }
  .panel { background:var(--panel); border:1px solid var(--line);
           border-radius:16px; padding:20px; margin-bottom:16px; }
  .panel h2 { font-size:14px; text-transform:uppercase;
              letter-spacing:.12em; color:var(--muted); margin:0 0 14px; }
  .empty { color:var(--muted); }
  .step { border-left:3px solid var(--line); padding:8px 0 8px 14px;
          margin:0 0 10px; animation:fade .3s ease both; }
  .step.pass { border-color:var(--ok); } .step.fail { border-color:var(--bad); }
  .step .head { font-weight:600; }
  .step .mark { font-size:12px; font-weight:700; margin-left:8px; }
  .pass .mark { color:var(--ok); } .fail .mark { color:var(--bad); }
  .step pre { color:var(--muted); white-space:pre-wrap; word-break:break-word;
              margin:6px 0 0; font-size:13px; }
  #answer { white-space:pre-wrap; line-height:1.6; }
  .tools { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr));
           gap:10px; }
  .tool { border:1px solid var(--line); border-radius:12px; padding:12px; }
  .tool b { display:block; margin-bottom:4px; }
  .tool span { color:var(--muted); font-size:13px; line-height:1.45; }
  @keyframes fade { from { opacity:0; transform:translateY(4px); } }
</style>
</head>
<body>
<header>
  <div class="brand">GenAI <span>Agentic Assistant</span></div>
  <div class="badge">Project 2 · Day 3 · works offline, no API key</div>
</header>
<main>
  <h1>Give it a task.<br>Watch it plan, act, check — and retry.</h1>
  <p class="sub">The agent breaks your task into steps, calls its tools,
     checks every result, and shows you the full trace as it happens.
     It remembers notes and past tasks between runs.</p>

  <form id="form">
    <input id="task" maxlength="500" autocomplete="off"
           placeholder="e.g. Add up the monthly costs in notes and save the total">
    <button id="run" type="submit">Run task</button>
  </form>
  <div class="chips" id="chips"></div>

  <section class="panel">
    <h2>Live trace</h2>
    <div id="trace"><p class="empty">No task yet — run one above and
       each step will appear here as the agent works.</p></div>
  </section>

  <section class="panel" id="answerPanel" hidden>
    <h2>Answer</h2>
    <div id="answer"></div>
  </section>

  <section class="panel">
    <h2>Tools the agent can call</h2>
    <div class="tools" id="tools"></div>
  </section>
</main>
<script>
const EXAMPLES = __EXAMPLES__;
const form = document.getElementById("form");
const input = document.getElementById("task");
const runBtn = document.getElementById("run");
const trace = document.getElementById("trace");
const answerPanel = document.getElementById("answerPanel");
const answer = document.getElementById("answer");
let stream = null;

const chips = document.getElementById("chips");
EXAMPLES.forEach(text => {
  const chip = document.createElement("button");
  chip.type = "button"; chip.className = "chip"; chip.textContent = text;
  chip.onclick = () => { input.value = text; form.requestSubmit(); };
  chips.appendChild(chip);
});

fetch("/api/tools").then(r => r.json()).then(data => {
  const box = document.getElementById("tools");
  data.tools.forEach(tool => {
    const card = document.createElement("div"); card.className = "tool";
    const name = document.createElement("b"); name.textContent = tool.name;
    const desc = document.createElement("span");
    desc.textContent = tool.description;
    card.append(name, desc); box.appendChild(card);
  });
}).catch(() => {});

function addStep(step) {
  const row = document.createElement("div");
  row.className = "step " + (step.passed ? "pass" : "fail");
  const head = document.createElement("div"); head.className = "head";
  head.textContent = "Attempt " + step.attempt + " · Step " +
    (step.step_index + 1) + " · " + step.tool;
  const mark = document.createElement("span"); mark.className = "mark";
  mark.textContent = step.passed ? "PASS" : "FAIL";
  head.appendChild(mark); row.appendChild(head);
  const detail = document.createElement("pre");
  detail.textContent = "args: " + JSON.stringify(step.args) +
    (step.error ? "\\nerror: " + step.error
                : "\\noutput: " + JSON.stringify(step.output));
  row.appendChild(detail); trace.appendChild(row);
}

form.addEventListener("submit", event => {
  event.preventDefault();
  const task = input.value.trim();
  if (!task) return;
  if (stream) stream.close();
  trace.replaceChildren(); answerPanel.hidden = true;
  runBtn.disabled = true; runBtn.textContent = "Working…";
  stream = new EventSource("/api/run?task=" + encodeURIComponent(task));
  stream.addEventListener("step", e => addStep(JSON.parse(e.data)));
  stream.addEventListener("done", e => {
    const result = JSON.parse(e.data);
    answer.textContent = result.answer +
      "\\n\\n(" + (result.success ? "Success" : "Failed") + " after " +
      result.attempts_used + " attempt(s).)";
    answerPanel.hidden = false;
    stream.close(); runBtn.disabled = false; runBtn.textContent = "Run task";
  });
  stream.onerror = () => {
    stream.close(); runBtn.disabled = false; runBtn.textContent = "Run task";
    if (!trace.children.length) {
      const p = document.createElement("p"); p.className = "empty";
      p.textContent = "The connection dropped — please try again.";
      trace.appendChild(p);
    }
  };
});
</script>
</body>
</html>
""".replace("__EXAMPLES__", json.dumps(EXAMPLE_TASKS))


if __name__ == "__main__":
    raise SystemExit(main())

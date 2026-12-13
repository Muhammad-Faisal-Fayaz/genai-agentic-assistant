"""Day 3 tests: the web UI page, API and live SSE trace."""

import json
import threading
import urllib.error
import urllib.request

import pytest

from src.agent import Agent
from src.web_ui import (EXAMPLE_TASKS, MAX_TASK_CHARS, PAGE_HTML,
                        make_server, run_task_stream, sse_event)


@pytest.fixture()
def base_url():
    server = make_server(host="127.0.0.1", port=0)  # free ephemeral port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def _get(url):
    with urllib.request.urlopen(url, timeout=10) as response:
        return response.status, response.headers, response.read().decode()


# -- the page ---------------------------------------------------------

def test_page_is_product_ui_with_task_form(base_url):
    status, headers, body = _get(base_url + "/")
    assert status == 200
    assert "text/html" in headers["Content-Type"]
    assert "GenAI" in body and "Agentic Assistant" in body
    assert 'id="task"' in body and "Live trace" in body
    for example in EXAMPLE_TASKS:  # example chips are on the page
        assert example in body


def test_page_never_injects_html():
    # Values are inserted with textContent only, so a task or tool
    # output containing markup cannot run as HTML.
    assert "innerHTML" not in PAGE_HTML
    assert "textContent" in PAGE_HTML


# -- JSON endpoints ---------------------------------------------------

def test_health(base_url):
    status, _, body = _get(base_url + "/api/health")
    data = json.loads(body)
    assert status == 200 and data["status"] == "ok" and data["day"] == 3


def test_tools_lists_the_five_agent_tools(base_url):
    _, _, body = _get(base_url + "/api/tools")
    names = {tool["name"] for tool in json.loads(body)["tools"]}
    assert names == {"calculator", "search", "notes", "file_reader",
                     "memory"}


def test_unknown_path_is_404(base_url):
    with pytest.raises(urllib.error.HTTPError) as excinfo:
        _get(base_url + "/nope")
    assert excinfo.value.code == 404


# -- the live run stream ----------------------------------------------

def test_run_stream_sends_steps_then_done(base_url):
    status, headers, body = _get(
        base_url + "/api/run?task=Add%2025000%20and%20500")
    assert status == 200
    assert headers["Content-Type"] == "text/event-stream"
    events = [frame for frame in body.split("\n\n") if frame.strip()]
    kinds = [frame.splitlines()[0] for frame in events]
    assert kinds[0] == "event: start"
    assert kinds[-1] == "event: done"
    assert "event: step" in kinds
    done = json.loads(events[-1].split("data: ", 1)[1])
    assert done["success"] is True
    assert "25500" in done["answer"]


def test_run_without_task_is_400(base_url):
    with pytest.raises(urllib.error.HTTPError) as excinfo:
        _get(base_url + "/api/run")
    assert excinfo.value.code == 400


def test_run_with_overlong_task_is_400(base_url):
    task = "a" * (MAX_TASK_CHARS + 1)
    with pytest.raises(urllib.error.HTTPError) as excinfo:
        _get(f"{base_url}/api/run?task={task}")
    assert excinfo.value.code == 400


def test_stream_helper_without_a_socket():
    frames = []
    result = run_task_stream("Add 2 and 3", frames.append, delay=0)
    text = b"".join(frames).decode()
    assert result.success
    assert text.startswith("event: start")
    assert "event: step" in text and "event: done" in text


def test_sse_event_format():
    assert sse_event("step", {"a": 1}) == b'event: step\ndata: {"a": 1}\n\n'


# -- the agent callback the stream relies on --------------------------

def test_on_step_fires_for_every_trace_entry_in_order(tmp_path,
                                                      monkeypatch):
    import src.config as cfg
    notes = tmp_path / "notes.md"
    notes.write_text("Internet: 3000 PKR\nGroceries: 8000 PKR\n",
                     encoding="utf-8")
    monkeypatch.setattr(cfg, "NOTES_FILE", notes)
    seen = []
    result = Agent().run(
        "Add up the monthly costs in notes and save the total",
        on_step=seen.append)
    assert [entry.tool for entry in seen] == [
        "notes", "calculator", "notes"]
    assert seen == result.trace


def test_broken_on_step_callback_cannot_break_the_agent():
    def explode(_entry):
        raise RuntimeError("watcher died")

    result = Agent().run("Add 2 and 3", on_step=explode)
    assert result.success and "5" in result.answer

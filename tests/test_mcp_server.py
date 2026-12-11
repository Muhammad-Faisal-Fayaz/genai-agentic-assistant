"""Tests for Day 2 — MCP server (the agent's tools over MCP).

Like Project 1's MCP tests: handlers are tested directly with an
isolated memory file, then a round-trip test runs the real MCP
protocol (initialize, tools/list, tools/call) over in-memory
streams — no live server process, no network.
"""

import json

import anyio
import pytest
from mcp.client.session import ClientSession
from mcp.shared.memory import create_client_server_memory_streams

from src.mcp_server import AgentTools, get_tools, server, set_tools
from src.memory import Memory

EXPECTED_TOOLS = ["calculator", "search", "notes", "file_reader",
                  "memory", "list-tools"]


@pytest.fixture()
def tools(tmp_path):
    return AgentTools(memory=Memory(tmp_path / "memory.json"))


# --- handlers -----------------------------------------------------------


def test_list_tools_handler(tools):
    result = tools.list_tools()
    assert result["count"] == 5
    assert {t["name"] for t in result["tools"]} == {
        "calculator", "search", "notes", "file_reader", "memory"}


def test_calculator_handler(tools):
    assert tools.calculator("3000 + 4500")["result"] == 7500


def test_search_handler_finds_laptop_line(tools):
    result = tools.search("laptop price")
    assert result["matches"]
    assert "85000" in result["matches"][0]["text"]


def test_memory_handler_remember_and_recall(tools):
    assert "Remembered" in tools.memory_tool(
        "remember", text="Exam is on Friday")
    found = tools.memory_tool("recall", query="exam")
    assert found["notes"][0]["text"] == "Exam is on Friday"
    assert tools.memory_tool("past_tasks") == {"tasks": []}


def test_handler_errors_raise_value_error(tools):
    with pytest.raises(ValueError):
        tools.calculator("__import__('os')")
    with pytest.raises(ValueError):
        tools.file_reader("../README.md")
    with pytest.raises(ValueError):
        tools.memory_tool("forget")


def test_get_tools_is_lazy_and_settable(tools):
    set_tools(tools)
    try:
        assert get_tools() is tools
    finally:
        set_tools(None)


# --- MCP protocol round-trip (in-memory streams) --------------------------


async def _with_client(tools, use_session):
    """Run ``use_session(session)`` against the MCP server over
    in-memory streams, with ``tools`` injected as the handler
    (same pattern as Project 1's test_mcp.py)."""
    set_tools(tools)
    try:
        async with create_client_server_memory_streams() as (
            client_streams,
            server_streams,
        ):
            init_options = \
                server._lowlevel_server.create_initialization_options()

            async def run_server():
                await server._lowlevel_server.run(
                    server_streams[0], server_streams[1], init_options)

            async with anyio.create_task_group() as tg:
                tg.start_soon(run_server)
                async with ClientSession(
                    client_streams[0], client_streams[1]
                ) as session:
                    await session.initialize()
                    result = await use_session(session)
                tg.cancel_scope.cancel()
            return result
    finally:
        set_tools(None)


def test_mcp_round_trip_lists_tools_and_calls_calculator(tools):
    async def use_session(session):
        listed = await session.list_tools()
        called = await session.call_tool(
            "calculator", {"expression": "3000 + 4500 + 1200"})
        return [t.name for t in listed.tools], called

    names, called = anyio.run(_with_client, tools, use_session)
    assert names == EXPECTED_TOOLS
    assert not called.is_error
    assert json.loads(called.content[0].text)["result"] == 8700


def test_mcp_round_trip_memory_across_calls(tools):
    async def use_session(session):
        await session.call_tool(
            "memory", {"action": "remember",
                       "text": "Laptop budget is 85000 PKR"})
        return await session.call_tool(
            "memory", {"action": "recall", "query": "laptop"})

    called = anyio.run(_with_client, tools, use_session)
    assert not called.is_error
    payload = json.loads(called.content[0].text)
    assert payload["notes"][0]["text"] == "Laptop budget is 85000 PKR"


def test_mcp_round_trip_unknown_tool_is_an_error(tools):
    async def use_session(session):
        return await session.call_tool("no_such_tool", {})

    called = anyio.run(_with_client, tools, use_session)
    assert called.is_error

"""MCP server: expose the agent's tools through Model Context Protocol.

Day 2 turns the Day 1 tool registry into a server any MCP client
(Claude Desktop, Cursor, ...) can call — no HTTP API in between. It
reuses Project 1's pattern (``genai-rag-mcp-assistant/src/
mcp_server.py``): the official ``mcp`` Python SDK over stdio, a plain
handler class tests can call directly, lazy default wiring, and JSON
string results.

Tools (each one is the same registry tool the agent itself uses —
nothing reimplemented):

* ``calculator`` — safe maths, no ``eval()``.
* ``search`` — TF-IDF retrieval over ``data/`` (see
  ``src/retrieval.py``; honestly TF-IDF, not embeddings).
* ``notes`` — read/append ``data/notes.md``.
* ``file_reader`` — read a text file, only inside ``data/``.
* ``memory`` — remember/recall facts and past tasks across runs.
* ``list-tools`` — the registry's tools with descriptions.

Usage:
    python -m src.mcp_server

Configure a client with ``mcp_config.example.json`` at the project
root (adjust the paths to your checkout).

An MCP server must keep stdout clean — it is the JSON-RPC channel —
so this module prints nothing.
"""

from __future__ import annotations

import argparse
import json
from typing import Any

from mcp.server.mcpserver import MCPServer

from src import config
from src.memory import Memory
from src.tools import ToolRegistry, default_registry

SERVER_NAME = config.MCP_SERVER_NAME
SERVER_INSTRUCTIONS = (
    "An agentic assistant's tools: 'calculator' for maths, 'search' "
    "for TF-IDF retrieval over the user's documents in data/, "
    "'notes' to read/append notes, 'file_reader' for files inside "
    "data/, and 'memory' to remember or recall facts and past tasks "
    "across runs."
)


class AgentTools:
    """The MCP tools as plain methods over a registry + memory.

    Kept separate from the MCP wiring so tests can call the handlers
    directly, without a live server. A failed tool raises
    ``ValueError`` with the tool's own error message, which the MCP
    layer reports to the client as a tool error.
    """

    def __init__(self, registry: ToolRegistry | None = None,
                 memory: Memory | None = None) -> None:
        self.registry = registry or default_registry()
        self.memory = memory if memory is not None else Memory()

    def _call(self, name: str, **kwargs: Any) -> Any:
        result = self.registry.call(name, **kwargs)
        if not result.success:
            raise ValueError(result.error or f"tool '{name}' failed")
        return result.output

    def calculator(self, expression: str) -> dict:
        return self._call("calculator", expression=expression)

    def search(self, query: str, top_k: int = 3) -> dict:
        return self._call("search", query=query, top_k=top_k)

    def notes(self, action: str, text: str = "") -> Any:
        return self._call("notes", action=action, text=text)

    def file_reader(self, path: str) -> dict:
        return self._call("file_reader", path=path)

    def memory_tool(self, action: str, text: str = "",
                    query: str = "") -> Any:
        # The registry's memory tool builds its own Memory() from
        # config; route through the injected one so tests (and any
        # caller with a custom memory file) stay isolated.
        if action == "remember":
            entry = self.memory.remember_note(text)
            return f"Remembered: {entry['text']}"
        if action == "recall":
            return self.memory.recall(query)
        if action == "past_tasks":
            return {"tasks": self.memory.past_tasks()}
        raise ValueError("memory 'action' must be 'remember', "
                         "'recall' or 'past_tasks'.")

    def list_tools(self) -> dict:
        tools = self.registry.list_tools()
        return {"tools": tools, "count": len(tools)}


# --- MCP wiring -------------------------------------------------------

_tools: AgentTools | None = None


def get_tools() -> AgentTools:
    """The tool handler, created lazily on first use.

    Lazy so importing this module (e.g. in tests) touches no files.
    """
    global _tools
    if _tools is None:
        _tools = AgentTools()
    return _tools


def set_tools(tools: AgentTools | None) -> None:
    """Replace the handler — tests inject an isolated one."""
    global _tools
    _tools = tools


server = MCPServer(name=SERVER_NAME, instructions=SERVER_INSTRUCTIONS)


@server.tool()
def calculator(expression: str) -> str:
    """Evaluate a maths expression, e.g. '3000 + 4500'. Only plain
    maths is allowed — no eval(), so it can never run code."""
    return json.dumps(get_tools().calculator(expression), indent=2)


@server.tool()
def search(query: str, top_k: int = 3) -> str:
    """TF-IDF search the documents in data/ and return the best
    matching lines (file, line, text, 0-1 score), ranked by
    relevance. Returns an empty match list — never invented text —
    when nothing matches."""
    return json.dumps(get_tools().search(query, top_k), indent=2)


@server.tool()
def notes(action: str, text: str = "") -> str:
    """Read the notes file (action='read') or append one line to it
    (action='write', with text)."""
    return json.dumps(get_tools().notes(action, text), indent=2)


@server.tool()
def file_reader(path: str) -> str:
    """Read a text file inside data/, e.g. 'guide.md'. Paths outside
    data/ are refused."""
    return json.dumps(get_tools().file_reader(path), indent=2)


@server.tool()
def memory(action: str, text: str = "", query: str = "") -> str:
    """Persistent memory across runs: action='remember' with text
    saves a fact, 'recall' with an optional query finds remembered
    notes and past tasks, 'past_tasks' lists recent tasks."""
    return json.dumps(
        get_tools().memory_tool(action, text, query), indent=2)


@server.tool(name="list-tools")
def list_tools() -> str:
    """List the agent's tools with their descriptions."""
    return json.dumps(get_tools().list_tools(), indent=2)


def main(argv: list[str] | None = None) -> int:
    """Run the MCP server on stdio: ``python -m src.mcp_server``."""
    parser = argparse.ArgumentParser(
        prog="python -m src.mcp_server",
        description="Serve the agent's tools as an MCP server "
                    "over stdio.",
    )
    parser.parse_args(argv)
    server.run(transport="stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

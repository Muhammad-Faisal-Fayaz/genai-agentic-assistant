"""Tool registry and the built-in tools.

A tool is a small function the agent can call. Every tool returns a
:class:`ToolResult` with three fields:

- ``success`` — True when the tool did what was asked, False otherwise.
- ``output`` — the result (a string, or a small dict) when it worked.
- ``error`` — a plain-English error message when it did not.

Tools validate their inputs first and never raise on bad input — they
return ``success=False`` instead, so the agent can see the failure,
retry, and report it honestly.

All five built-in tools work fully offline with no API key.
(Day 2 upgraded search to TF-IDF ranking and added the memory tool.)
"""

from __future__ import annotations

import ast
import operator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from src import config
from src.memory import Memory
from src.retrieval import search_documents, tokenize


@dataclass
class ToolResult:
    """What one tool call returns."""

    success: bool
    output: Any = None
    error: str | None = None

    def __bool__(self) -> bool:  # so `if result:` reads naturally
        return self.success


@dataclass
class Tool:
    """One registered tool: a name, a short description, and a function."""

    name: str
    description: str
    func: Callable[..., ToolResult]


class ToolRegistry:
    """Holds the tools the agent may call.

    Usage::

        registry = ToolRegistry()
        registry.register("calculator", "Adds numbers.", my_func)
        result = registry.call("calculator", expression="2 + 3")
    """

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, name: str, description: str,
                 func: Callable[..., ToolResult]) -> None:
        """Add (or replace) a tool under ``name``."""
        if not name or not isinstance(name, str):
            raise ValueError("tool name must be a non-empty string")
        if not callable(func):
            raise ValueError(f"tool '{name}' needs a callable function")
        self._tools[name] = Tool(name=name, description=description,
                                 func=func)

    def list_tools(self) -> list[dict[str, str]]:
        """All registered tools as ``{"name": ..., "description": ...}``."""
        return [{"name": t.name, "description": t.description}
                for t in self._tools.values()]

    def has(self, name: str) -> bool:
        """True when a tool with this name is registered."""
        return name in self._tools

    def call(self, name: str, **kwargs: Any) -> ToolResult:
        """Call a tool by name.

        Unknown tools and tools that raise are reported as failed
        results, never as exceptions — the agent loop depends on that.
        """
        tool = self._tools.get(name)
        if tool is None:
            return ToolResult(
                success=False,
                error=f"Unknown tool: '{name}'. "
                      f"Available tools: {', '.join(self._tools) or 'none'}.")
        try:
            result = tool.func(**kwargs)
        except TypeError as exc:
            return ToolResult(
                success=False,
                error=f"Bad arguments for tool '{name}': {exc}")
        except Exception as exc:  # a tool must never crash the agent
            return ToolResult(
                success=False,
                error=f"Tool '{name}' failed: {exc}")
        if not isinstance(result, ToolResult):
            return ToolResult(
                success=False,
                error=f"Tool '{name}' returned a bad result "
                      f"(expected ToolResult, got {type(result).__name__}).")
        return result


# ---------------------------------------------------------------------------
# Built-in tools
# ---------------------------------------------------------------------------

# Safe calculator: only these operators are allowed, so an expression can
# never run code. No eval() anywhere.
_ALLOWED_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _eval_node(node: ast.AST) -> float:
    """Evaluate one node of a parsed maths expression."""
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_OPERATORS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        return _ALLOWED_OPERATORS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_OPERATORS:
        return _ALLOWED_OPERATORS[type(node.op)](_eval_node(node.operand))
    raise ValueError(f"not allowed in a calculation: {type(node).__name__}")


def calculator(expression: str) -> ToolResult:
    """Evaluate a maths expression, e.g. ``"3000 + 4500 + 1200"``.

    Only numbers and + - * / % ** ( ) are allowed. Anything else is
    rejected with a clear error.
    """
    if not isinstance(expression, str) or not expression.strip():
        return ToolResult(success=False,
                          error="calculator needs an 'expression' string, "
                                "e.g. '2 + 3'.")
    if len(expression) > 200:
        return ToolResult(success=False,
                          error="calculator expression is too long "
                                "(max 200 characters).")
    try:
        tree = ast.parse(expression, mode="eval")
        value = _eval_node(tree)
    except SyntaxError:
        return ToolResult(success=False,
                          error=f"calculator could not read the expression: "
                                f"'{expression}'.")
    except ZeroDivisionError:
        return ToolResult(success=False,
                          error="calculator cannot divide by zero.")
    except ValueError as exc:
        return ToolResult(success=False, error=f"calculator: {exc}")
    if value != value or value in (float("inf"), float("-inf")):
        return ToolResult(success=False,
                          error="calculator result is not a real number.")
    # Whole numbers print as 10500, not 10500.0.
    pretty: int | float = int(value) if float(value).is_integer() else value
    return ToolResult(success=True,
                      output={"expression": expression.strip(),
                              "result": pretty})


def search(query: str, top_k: int = 3) -> ToolResult:
    """TF-IDF search over the documents in ``data/`` (Day 2).

    Ranks each document line by TF-IDF cosine similarity (see
    ``src/retrieval.py``): rare matching words count far more than
    common ones, so the line that answers the question wins. This is
    the light, offline, standard-library cousin of Project 1's
    DocuAsk retrieval — honestly TF-IDF, not embeddings/ChromaDB.
    Returns the best lines with file, line number, text and score.
    """
    if not isinstance(query, str) or not query.strip():
        return ToolResult(success=False,
                          error="search needs a 'query' string.")
    if not isinstance(top_k, int) or top_k < 1 or top_k > 10:
        return ToolResult(success=False,
                          error="search 'top_k' must be a whole number "
                                "between 1 and 10.")
    if not tokenize(query):
        return ToolResult(success=False,
                          error="search query has no searchable words.")
    return ToolResult(success=True,
                      output={"query": query.strip(),
                              "matches": search_documents(query, top_k)})


def notes(action: str, text: str = "") -> ToolResult:
    """Write to, or read from, the local notes file (``data/notes.md``).

    ``action="read"`` returns the whole file (empty string when there
    is nothing yet). ``action="write"`` appends one line.
    """
    if action not in ("read", "write"):
        return ToolResult(success=False,
                          error="notes 'action' must be 'read' or 'write'.")
    if action == "read":
        if not config.NOTES_FILE.exists():
            return ToolResult(success=True, output="")
        return ToolResult(success=True,
                          output=config.NOTES_FILE.read_text(
                              encoding="utf-8"))
    if not isinstance(text, str) or not text.strip():
        return ToolResult(success=False,
                          error="notes 'write' needs a non-empty 'text'.")
    config.NOTES_FILE.parent.mkdir(parents=True, exist_ok=True)
    with config.NOTES_FILE.open("a", encoding="utf-8") as f:
        f.write(text.strip() + "\n")
    return ToolResult(success=True,
                      output=f"Saved to notes: {text.strip()}")


def file_reader(path: str) -> ToolResult:
    """Read a text file — but only inside the sandboxed ``data/`` folder.

    Any path that escapes the folder (``../`` tricks included) is
    refused. This keeps the agent from reading files it should not.
    """
    if not isinstance(path, str) or not path.strip():
        return ToolResult(success=False,
                          error="file_reader needs a 'path', e.g. "
                                "'guide.md'.")
    target = (config.SANDBOX_DIR / path).resolve()
    if not target.is_relative_to(config.SANDBOX_DIR.resolve()):
        return ToolResult(success=False,
                          error=f"file_reader refuses paths outside "
                                f"data/: '{path}'.")
    if not target.exists():
        return ToolResult(success=False,
                          error=f"file_reader could not find '{path}' "
                                f"in data/.")
    if target.is_dir():
        return ToolResult(success=False,
                          error=f"file_reader needs a file, not a folder: "
                                f"'{path}'.")
    if target.stat().st_size > 100_000:
        return ToolResult(success=False,
                          error=f"file_reader refuses files over 100 KB: "
                                f"'{path}'.")
    try:
        content = target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return ToolResult(success=False,
                          error=f"file_reader can only read text files: "
                                f"'{path}'.")
    return ToolResult(success=True,
                      output={"file": target.name, "content": content})



def memory(action: str, text: str = "", query: str = "") -> ToolResult:
    """The agent's persistent memory (Day 2, ``data/memory.json``).

    - ``action="remember"`` with ``text`` — save a fact for later runs.
    - ``action="recall"`` with optional ``query`` — find remembered
      notes and past tasks (empty query returns everything).
    - ``action="past_tasks"`` — the most recent tasks, newest first.
    """
    store = Memory()
    if action == "remember":
        try:
            entry = store.remember_note(text)
        except ValueError as exc:
            return ToolResult(success=False, error=str(exc))
        return ToolResult(success=True,
                          output=f"Remembered: {entry['text']}")
    if action == "recall":
        return ToolResult(success=True, output=store.recall(query))
    if action == "past_tasks":
        return ToolResult(success=True,
                          output={"tasks": store.past_tasks()})
    return ToolResult(success=False,
                      error="memory 'action' must be 'remember', "
                            "'recall' or 'past_tasks'.")


def default_registry() -> ToolRegistry:
    """A registry with all five built-in tools registered."""
    registry = ToolRegistry()
    registry.register(
        "calculator",
        "Evaluate a maths expression, e.g. '3000 + 4500'.",
        calculator)
    registry.register(
        "search",
        "TF-IDF search the documents in data/ and return the "
        "best matching lines, ranked by relevance.",
        search)
    registry.register(
        "notes",
        "Read the notes file, or append one line to it "
        "(action='read' or 'write').",
        notes)
    registry.register(
        "memory",
        "Persistent memory across runs: action='remember' saves a "
        "fact, 'recall' finds remembered notes/past tasks, "
        "'past_tasks' lists recent tasks.",
        memory)
    registry.register(
        "file_reader",
        "Read a text file inside data/ (paths outside data/ are refused).",
        file_reader)
    return registry

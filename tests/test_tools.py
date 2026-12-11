"""Tests for src.tools — the tool registry and the built-in tools.

No API key or network needed: everything here runs offline.
"""

import pytest

from src.tools import ToolRegistry, ToolResult, default_registry


@pytest.fixture()
def registry():
    return default_registry()


# --- registry ----------------------------------------------------------


def test_register_and_list(registry):
    names = {t["name"] for t in registry.list_tools()}
    assert names == {"calculator", "search", "notes", "file_reader", "memory"}


def test_register_custom_tool():
    registry = ToolRegistry()
    registry.register("shout", "Uppercase text.",
                      lambda text: ToolResult(success=True,
                                              output=text.upper()))
    result = registry.call("shout", text="hello")
    assert result.success
    assert result.output == "HELLO"


def test_register_rejects_bad_name():
    registry = ToolRegistry()
    with pytest.raises(ValueError):
        registry.register("", "no name", lambda: ToolResult(True))


def test_call_unknown_tool_returns_error_not_exception(registry):
    result = registry.call("does_not_exist", x=1)
    assert not result.success
    assert "Unknown tool" in result.error
    assert "calculator" in result.error  # it lists what is available


def test_call_with_wrong_arguments_returns_error(registry):
    result = registry.call("calculator", wrong_arg="2 + 3")
    assert not result.success
    assert "Bad arguments" in result.error


def test_tool_that_raises_is_reported_as_failure():
    registry = ToolRegistry()

    def boom():
        raise RuntimeError("kaboom")

    registry.register("boom", "Always crashes.", boom)
    result = registry.call("boom")
    assert not result.success
    assert "kaboom" in result.error


# --- calculator ----------------------------------------------------------


def test_calculator_adds(registry):
    result = registry.call("calculator", expression="3000 + 4500 + 1200")
    assert result.success
    assert result.output["result"] == 8700


def test_calculator_rejects_code(registry):
    # Anything that is not plain maths is refused — no eval() here.
    result = registry.call("calculator",
                           expression="__import__('os').system('ls')")
    assert not result.success


def test_calculator_rejects_divide_by_zero(registry):
    result = registry.call("calculator", expression="10 / 0")
    assert not result.success
    assert "zero" in result.error


def test_calculator_rejects_empty_expression(registry):
    result = registry.call("calculator", expression="   ")
    assert not result.success


# --- search ---------------------------------------------------------------


def test_search_finds_a_line(registry):
    result = registry.call("search", query="laptop price")
    assert result.success
    assert result.output["query"] == "laptop price"
    texts = [m["text"] for m in result.output["matches"]]
    assert any("85000" in t for t in texts)


def test_search_no_match_is_still_success(registry):
    result = registry.call("search", query="zebra astronaut")
    assert result.success
    assert result.output["matches"] == []


def test_search_rejects_bad_top_k(registry):
    result = registry.call("search", query="laptop", top_k=0)
    assert not result.success


# --- notes -----------------------------------------------------------------


def test_notes_write_then_read(tmp_path, monkeypatch):
    import src.config as cfg
    notes_file = tmp_path / "notes.md"
    monkeypatch.setattr(cfg, "NOTES_FILE", notes_file)
    registry = default_registry()
    written = registry.call("notes", action="write",
                            text="Test note 123")
    assert written.success
    read = registry.call("notes", action="read")
    assert read.success
    assert "Test note 123" in read.output


def test_notes_read_empty_file_is_success(tmp_path, monkeypatch):
    import src.config as cfg
    monkeypatch.setattr(cfg, "NOTES_FILE", tmp_path / "missing.md")
    registry = default_registry()
    result = registry.call("notes", action="read")
    assert result.success
    assert result.output == ""


def test_notes_rejects_bad_action(registry):
    result = registry.call("notes", action="delete")
    assert not result.success


def test_notes_rejects_empty_write(registry):
    result = registry.call("notes", action="write", text="   ")
    assert not result.success


# --- file_reader -------------------------------------------------------------


def test_file_reader_reads_inside_data(registry):
    result = registry.call("file_reader", path="guide.md")
    assert result.success
    assert "laptop" in result.output["content"].lower()


def test_file_reader_refuses_paths_outside_data(registry):
    for bad in ("../README.md", "/etc/passwd", "../../secret.txt"):
        result = registry.call("file_reader", path=bad)
        assert not result.success, bad
        assert "outside" in result.error
    # A Windows-style path is just a (missing) filename on Linux — it
    # still fails, and still stays inside data/.
    result = registry.call("file_reader", path="..\\..\\secret.txt")
    assert not result.success


def test_file_reader_missing_file(registry):
    result = registry.call("file_reader", path="nope.md")
    assert not result.success
    assert "could not find" in result.error

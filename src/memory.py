"""Persistent memory: notes and past tasks that survive between runs.

Day 1's agent forgot everything when the process ended. Day 2 gives
it a small memory stored as JSON in ``data/memory.json``:

- ``notes`` — facts the user asked the agent to remember.
- ``tasks`` — every task the agent ran, with its result.

The file is local working data (gitignored, like ``data/notes.md``);
``data/memory.template.json`` shows its shape. Because it is a plain
file, a brand-new agent process reads exactly what an earlier process
wrote — the tests and the demo prove that with a fresh instance and a
fresh subprocess.

No database and no API key: the standard library ``json`` module is
enough for a memory this size.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from src import config


def _now() -> str:
    """Current time as an ISO string, e.g. ``2026-12-11T21:30:00+00:00``."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Memory:
    """Notes + past tasks, stored in one JSON file.

    Usage::

        memory = Memory()                      # data/memory.json
        memory.remember_note("Laptop budget is 85000 PKR")
        memory.record_task("Add 2 and 3", success=True,
                           answer="Done. 2 + 3 = 5.", attempts=1)

        later = Memory()                       # a new run
        later.recall("laptop")                 # finds the note
        later.past_tasks()                     # finds the task
    """

    def __init__(self, path: str | Path | None = None) -> None:
        # Read the config at construction time (not import time) so
        # tests can point MEMORY_FILE at a throwaway file.
        self.path = Path(path) if path is not None else config.MEMORY_FILE

    # -- file handling ---------------------------------------------------

    def _load(self) -> dict:
        """Read the memory file; a missing or damaged file means empty."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"notes": [], "tasks": []}
        if not isinstance(data, dict):
            return {"notes": [], "tasks": []}
        return {"notes": list(data.get("notes", [])),
                "tasks": list(data.get("tasks", []))}

    def _save(self, data: dict) -> None:
        """Write the memory file atomically (temp file + rename), so a
        crash halfway through can never leave a half-written file."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=self.path.parent,
                                        suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
                f.write("\n")
            os.replace(tmp_name, self.path)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise

    # -- notes -------------------------------------------------------------

    def remember_note(self, text: str) -> dict:
        """Save one fact to memory. Returns the saved entry."""
        if not isinstance(text, str) or not text.strip():
            raise ValueError("memory needs a non-empty note text.")
        entry = {"text": text.strip(), "created_at": _now()}
        data = self._load()
        data["notes"].append(entry)
        self._save(data)
        return entry

    def notes(self) -> list[dict]:
        """All remembered notes, oldest first."""
        return self._load()["notes"]

    # -- past tasks ----------------------------------------------------------

    def record_task(self, task: str, *, success: bool, answer: str,
                    attempts: int) -> dict:
        """Record one finished task (success or honest failure)."""
        entry = {
            "task": task,
            "success": bool(success),
            "answer": answer,
            "attempts": attempts,
            "created_at": _now(),
        }
        data = self._load()
        data["tasks"].append(entry)
        self._save(data)
        return entry

    def past_tasks(self, limit: int = 10) -> list[dict]:
        """The most recent tasks, newest first."""
        if not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive whole number.")
        return list(reversed(self._load()["tasks"]))[:limit]

    # -- recall ----------------------------------------------------------------

    def recall(self, query: str = "") -> dict:
        """Find remembered notes and past tasks matching ``query``.

        An empty query returns everything. Matching is simple
        word overlap — memory is small, so this stays easy to explain.
        """
        words = {w for w in query.lower().split() if w}
        data = self._load()

        def matches(text: str) -> bool:
            if not words:
                return True
            lowered = text.lower()
            return any(w in lowered for w in words)

        return {
            "query": query,
            "notes": [n for n in data["notes"]
                      if matches(n.get("text", ""))],
            "tasks": [t for t in reversed(data["tasks"])
                      if matches(t.get("task", "") + " "
                                 + t.get("answer", ""))],
        }

    def clear(self) -> None:
        """Forget everything (used by the demo to start clean)."""
        self._save({"notes": [], "tasks": []})

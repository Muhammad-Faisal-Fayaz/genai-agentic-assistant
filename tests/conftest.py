"""Shared test setup.

Day 2: the agent records every task in persistent memory. Point
that memory at a throwaway file for every test, so the suite never
touches the real ``data/memory.json``.
"""

import pytest

import src.config as cfg


@pytest.fixture(autouse=True)
def isolated_memory(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "MEMORY_FILE", tmp_path / "memory.json")

"""Configuration for the agentic assistant.

Day 1: paths and agent-loop settings. Later days add the MCP server
settings (Day 2), the web UI settings (Day 3) and the deployment
settings (Day 4).
"""

from pathlib import Path

# Project root: the directory containing src/, data/, tests/.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = PROJECT_ROOT / "data"
NOTES_FILE = DATA_DIR / "notes.md"

# Agent loop (Day 1): how many times the agent may retry a failed plan
# before it gives up and says so honestly.
MAX_ATTEMPTS = 3

# How many tool calls one task may use at most. A plan longer than this
# is refused instead of running forever.
MAX_STEPS = 10

# The planner is a small local rule-based planner (see src/planner.py).
# No LLM API key is needed. The name is a stub so a real model can be
# plugged in later without changing the agent loop.
MODEL = "local-rule-based-planner-v1"

# The file reader tool may only open files inside this folder.
SANDBOX_DIR = DATA_DIR

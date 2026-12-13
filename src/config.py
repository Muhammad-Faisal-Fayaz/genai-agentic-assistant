"""Configuration for the agentic assistant.

Day 1: paths and agent-loop settings. Day 2 adds the memory file
and MCP server name. Day 3 adds the web UI host/port. Day 4 adds
the deployment settings.
"""

from pathlib import Path

# Project root: the directory containing src/, data/, tests/.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = PROJECT_ROOT / "data"
NOTES_FILE = DATA_DIR / "notes.md"

# Day 2 memory: remembered notes + past tasks, as JSON. Local working
# data (gitignored); data/memory.template.json shows its shape.
MEMORY_FILE = DATA_DIR / "memory.json"

# Day 2 MCP server name, as MCP clients (Claude, Cursor, ...) see it.
MCP_SERVER_NAME = "genai-agentic-assistant"

# Day 3 web UI: localhost by default (the PORT environment variable
# overrides the port, which is how most hosts assign one).
WEB_HOST = "127.0.0.1"
WEB_PORT = 8000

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

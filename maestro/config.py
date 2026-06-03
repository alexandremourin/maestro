"""Central configuration for maestro.

Bounds (fan-out, depth, timeouts) live here so the hierarchy always terminates
and stays cost-controlled. Everything is overridable via environment variables.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"

# --- Hierarchy bounds (guarantee termination + bounded cost) -----------------
MIN_SUBTASKS = int(os.getenv("MAESTRO_MIN_SUBTASKS", "3"))
MAX_SUBTASKS = int(os.getenv("MAESTRO_MAX_SUBTASKS", "5"))
# How many workers may run concurrently.
MAX_PARALLEL = int(os.getenv("MAESTRO_MAX_PARALLEL", "5"))
# Per-worker wall-clock budget; a slow worker is cancelled and degrades gracefully.
WORKER_TIMEOUT_S = float(os.getenv("MAESTRO_WORKER_TIMEOUT_S", "90"))
# Depth of the tree: 1 = planner -> workers -> synth (no recursive sub-planning).
MAX_DEPTH = int(os.getenv("MAESTRO_MAX_DEPTH", "1"))

# --- Search ------------------------------------------------------------------
# Results fetched per worker query.
SEARCH_RESULTS_PER_QUERY = int(os.getenv("MAESTRO_SEARCH_RESULTS", "5"))
# Backend: "duckduckgo" (no key), "tavily", or "exa".
SEARCH_BACKEND = os.getenv("MAESTRO_SEARCH_BACKEND", "duckduckgo")

# --- LLM ---------------------------------------------------------------------
ANTHROPIC_MODEL = os.getenv("MAESTRO_ANTHROPIC_MODEL", "claude-sonnet-4-6")
OPENAI_MODEL = os.getenv("MAESTRO_OPENAI_MODEL", "gpt-4o-mini")
LLM_TEMPERATURE = float(os.getenv("MAESTRO_LLM_TEMPERATURE", "0.2"))
LLM_MAX_TOKENS = int(os.getenv("MAESTRO_LLM_MAX_TOKENS", "1500"))


def active_provider() -> str | None:
    """Which LLM provider we can use given the available keys."""
    if os.getenv("ANTHROPIC_API_KEY"):
        return "anthropic"
    if os.getenv("OPENAI_API_KEY"):
        return "openai"
    return None


def has_llm_key() -> bool:
    return active_provider() is not None

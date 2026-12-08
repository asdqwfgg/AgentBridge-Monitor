"""Unified read-only monitor for the Codex x DeepSeek execution chain.

This package only reads local state: the AgentBridge SQLite database (opened
read-only), AgentBridge NDJSON logs, DSH sessions, Codex rollouts and the
research output tree. It never writes to any of them, never starts an agent and
never calls an LLM.
"""

__version__ = "2.1.1"

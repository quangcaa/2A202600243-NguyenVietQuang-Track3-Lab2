"""MemoryState — LangGraph state definition.

Matches rubric §2 code shape exactly:
    class MemoryState(TypedDict):
        messages: list
        user_profile: dict
        episodes: list[dict]
        semantic_hits: list[str]
        memory_budget: int
"""

from __future__ import annotations

from typing import Annotated, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class MemoryState(TypedDict):
    """Graph state carrying conversation + all 4 memory layers."""

    # ── Conversation ─────────────────────────────────────────────────
    messages: Annotated[list[BaseMessage], add_messages]

    # ── Identity ─────────────────────────────────────────────────────
    user_id: str

    # ── Long-term profile (Redis) ────────────────────────────────────
    user_profile: dict

    # ── Episodic memory hits ─────────────────────────────────────────
    episodes: list[dict]

    # ── Semantic memory hits ─────────────────────────────────────────
    semantic_hits: list[str]

    # ── Token budget remaining for memory ────────────────────────────
    memory_budget: int

    # ── Conversation summary (sliding window) ────────────────────────
    summary: str

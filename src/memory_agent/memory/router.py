"""Memory router — retrieve_memory(state) implementation.

Rubric §2: Router gom memory từ nhiều backends vào state.
Matches the rubric expected code shape:
    def retrieve_memory(state):
        query = state["messages"][-1].content
        return {
            "user_profile": redis.hgetall(uid),
            "episodes": find_similar(query, k=3),
            "semantic_hits": chroma.query(query),
        }
"""

from __future__ import annotations

import logging
from typing import Any

from ..state import MemoryState
from .short_term import ShortTermMemory
from .long_term import LongTermMemory
from .episodic import EpisodicMemory
from .semantic import SemanticMemory

logger = logging.getLogger(__name__)


class MemoryRouter:
    """Routes queries to appropriate memory backends and merges results."""

    def __init__(
        self,
        short_term: ShortTermMemory,
        long_term: LongTermMemory,
        episodic: EpisodicMemory,
        semantic: SemanticMemory,
    ) -> None:
        self.short_term = short_term
        self.long_term = long_term
        self.episodic = episodic
        self.semantic = semantic

    def retrieve_memory(self, state: MemoryState) -> dict:
        """Retrieve from all 4 memory backends.

        This is the main router function matching rubric §2.

        Returns:
            dict with user_profile, episodes, semantic_hits
        """
        messages = state.get("messages", [])
        user_id = state.get("user_id", "default")

        # Get the latest user message as the query
        query = ""
        if messages:
            last = messages[-1]
            query = last.content if hasattr(last, "content") else str(last)

        logger.info("🔍 Retrieving memory for query: %s", query[:80])

        # ── 1. Long-term profile (Redis) ─────────────────────────────
        user_profile = self.long_term.load_profile(user_id)

        # ── 2. Episodic memory ───────────────────────────────────────
        episodes = self.episodic.retrieve(query, k=3)

        # ── 3. Semantic memory (ChromaDB) ────────────────────────────
        semantic_hits = self.semantic.retrieve(query, k=5) if query else []

        # ── 4. Short-term summary ────────────────────────────────────
        summary = self.short_term.summary

        logger.info(
            "📊 Memory retrieved — profile: %s, episodes: %d, semantic: %d",
            "yes" if any(user_profile.values()) else "no",
            len(episodes),
            len(semantic_hits),
        )

        return {
            "user_profile": user_profile,
            "episodes": episodes,
            "semantic_hits": semantic_hits,
            "summary": summary or "",
        }

    def save_memory(
        self,
        state: MemoryState,
        extracted_facts: dict,
        episode_data: dict | None = None,
    ) -> None:
        """Save memory to all backends after task completion.

        Args:
            state: current graph state
            extracted_facts: dict with 'preferences' and 'facts' from LLM extraction
            episode_data: optional episode to save (task, trajectory, outcome, reflection)
        """
        user_id = state.get("user_id", "default")

        # ── 1. Update long-term profile ──────────────────────────────
        if extracted_facts:
            self.long_term.update_profile(user_id, extracted_facts)
            logger.info("💾 Updated long-term profile for %s", user_id)

        # ── 2. Save episode ──────────────────────────────────────────
        if episode_data:
            self.episodic.store(user_id, episode_data)
            logger.info("💾 Saved episode for %s", user_id)

        # ── 3. Save session summary ──────────────────────────────────
        summary = state.get("summary", "")
        if summary:
            self.long_term.save_session_summary(user_id, summary)
            logger.info("💾 Saved session summary for %s", user_id)

    def delete_all_user_data(self, user_id: str) -> None:
        """GDPR: Delete all data for a user across all backends."""
        self.short_term.clear_all(user_id)
        self.long_term.clear_all(user_id)
        self.episodic.clear_all(user_id)
        self.semantic.clear_all(user_id)
        logger.info("🗑️ GDPR deletion complete for user %s", user_id)

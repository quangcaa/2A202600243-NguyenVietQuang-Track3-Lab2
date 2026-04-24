"""Episodic memory — JSON-based experience log.

Stores tuples: (task, trajectory, outcome, reflection, timestamp)
- Agent learns from past trajectories
- Similarity search on task descriptions
- Importance decay over time
- LRU eviction when capacity exceeded
"""

from __future__ import annotations

import json
import logging
import math
import os
import time
from datetime import datetime
from typing import Any

from .base import MemoryBackend
from ..config import (
    EPISODIC_LOG_PATH,
    EPISODIC_MAX_EPISODES,
    EPISODIC_TOP_K,
    EPISODIC_DECAY_RATE,
)

logger = logging.getLogger(__name__)


class EpisodicMemory(MemoryBackend):
    """JSON file-backed episodic memory with importance decay."""

    def __init__(self, log_path: str = EPISODIC_LOG_PATH) -> None:
        self._log_path = log_path
        self._episodes: list[dict] = []
        self._load()

    # ── Persistence ──────────────────────────────────────────────────

    def _load(self) -> None:
        """Load episodes from JSON file."""
        if os.path.exists(self._log_path):
            try:
                with open(self._log_path, "r", encoding="utf-8") as f:
                    self._episodes = json.load(f)
                logger.info("📖 Loaded %d episodes", len(self._episodes))
            except (json.JSONDecodeError, IOError):
                self._episodes = []
        else:
            os.makedirs(os.path.dirname(self._log_path) or ".", exist_ok=True)
            self._episodes = []

    def _save(self) -> None:
        """Persist episodes to JSON file."""
        os.makedirs(os.path.dirname(self._log_path) or ".", exist_ok=True)
        with open(self._log_path, "w", encoding="utf-8") as f:
            json.dump(self._episodes, f, ensure_ascii=False, indent=2)

    # ── MemoryBackend interface ──────────────────────────────────────

    def store(self, key: str, data: Any) -> None:
        """Store an episode.

        Args:
            key: user_id
            data: dict with keys: task, trajectory, outcome, reflection
        """
        episode = {
            "id": f"ep_{int(time.time() * 1000)}",
            "user_id": key,
            "task": data.get("task", ""),
            "trajectory": data.get("trajectory", ""),
            "outcome": data.get("outcome", ""),
            "reflection": data.get("reflection", ""),
            "timestamp": datetime.now().isoformat(),
            "access_count": 0,
            "importance": 1.0,
        }
        self._episodes.append(episode)

        # LRU eviction if over capacity
        if len(self._episodes) > EPISODIC_MAX_EPISODES:
            self._evict_lru()

        self._save()
        logger.info("📝 Stored episode: %s", episode["task"][:50])

    def retrieve(self, query: str, k: int = EPISODIC_TOP_K) -> list[dict]:
        """Find similar episodes by keyword overlap + importance scoring."""
        if not self._episodes:
            return []

        query_words = set(query.lower().split())
        scored = []

        for ep in self._episodes:
            # Similarity: word overlap between query and task
            task_words = set(ep["task"].lower().split())
            traj_words = set(ep["trajectory"].lower().split())
            all_words = task_words | traj_words

            if not all_words:
                continue

            overlap = len(query_words & all_words)
            similarity = overlap / max(len(query_words), 1)

            # Importance decay over time
            days_old = self._days_since(ep["timestamp"])
            decayed_importance = ep["importance"] * (EPISODIC_DECAY_RATE ** days_old)

            # Combined score
            score = similarity * 0.7 + decayed_importance * 0.3

            if score > 0.05:  # minimum threshold
                scored.append((score, ep))

        # Sort by score descending
        scored.sort(key=lambda x: x[0], reverse=True)

        # Update access count for retrieved episodes
        results = []
        for score, ep in scored[:k]:
            ep["access_count"] += 1
            results.append(ep)

        if results:
            self._save()

        return results

    def delete(self, key: str) -> bool:
        """Delete episode by id."""
        before = len(self._episodes)
        self._episodes = [ep for ep in self._episodes if ep["id"] != key]
        if len(self._episodes) < before:
            self._save()
            return True
        return False

    def clear_all(self, user_id: str) -> None:
        """Delete all episodes for a user."""
        self._episodes = [
            ep for ep in self._episodes if ep.get("user_id") != user_id
        ]
        self._save()
        logger.info("🗑️ Cleared all episodes for user %s", user_id)

    # ── Helpers ──────────────────────────────────────────────────────

    def _evict_lru(self) -> None:
        """Remove least-recently-used episodes."""
        # Sort by access_count (ascending), then by timestamp (oldest first)
        self._episodes.sort(
            key=lambda ep: (ep.get("access_count", 0), ep.get("timestamp", "")),
        )
        # Remove oldest/least-accessed
        removed = self._episodes[: len(self._episodes) - EPISODIC_MAX_EPISODES]
        self._episodes = self._episodes[len(removed):]
        logger.info("🗑️ Evicted %d episodes (LRU)", len(removed))

    @staticmethod
    def _days_since(iso_timestamp: str) -> float:
        """Calculate days since the given ISO timestamp."""
        try:
            dt = datetime.fromisoformat(iso_timestamp)
            return (datetime.now() - dt).total_seconds() / 86400
        except (ValueError, TypeError):
            return 0.0

    def get_all_episodes(self, user_id: str | None = None) -> list[dict]:
        """Get all episodes, optionally filtered by user_id."""
        if user_id:
            return [ep for ep in self._episodes if ep.get("user_id") == user_id]
        return list(self._episodes)

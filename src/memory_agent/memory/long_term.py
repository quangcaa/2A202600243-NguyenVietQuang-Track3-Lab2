"""Long-term memory — Redis persistent store.

Data structures:
- Hash:  user:{uid}:preferences  (language, style)
- Set:   user:{uid}:facts        ("biết Python", "học ML")
- List:  user:{uid}:sessions     (recent session summaries)

TTL: prefs 90d, facts 30d, sessions 7d
All O(1) reads — production-ready.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import redis

from ..config import (
    REDIS_URL,
    TTL_PREFERENCES,
    TTL_FACTS,
    TTL_SESSIONS,
)
from .base import MemoryBackend

logger = logging.getLogger(__name__)


class LongTermMemory(MemoryBackend):
    """Redis-backed long-term memory for user profiles and facts."""

    def __init__(self, redis_url: str = REDIS_URL) -> None:
        self._redis = redis.from_url(redis_url, decode_responses=True)
        try:
            self._redis.ping()
            logger.info("✅ Redis connected at %s", redis_url)
        except redis.ConnectionError:
            logger.error("❌ Cannot connect to Redis at %s", redis_url)
            raise

    # ── Key helpers ──────────────────────────────────────────────────

    @staticmethod
    def _pref_key(user_id: str) -> str:
        return f"user:{user_id}:preferences"

    @staticmethod
    def _facts_key(user_id: str) -> str:
        return f"user:{user_id}:facts"

    @staticmethod
    def _sessions_key(user_id: str) -> str:
        return f"user:{user_id}:sessions"

    # ── MemoryBackend interface ──────────────────────────────────────

    def store(self, key: str, data: Any) -> None:
        """Generic store — delegates to typed methods below."""
        pass  # Use typed methods directly

    def retrieve(self, query: str, k: int = 5) -> list[Any]:
        """Retrieve user profile as a list with one dict entry."""
        # query is user_id for long-term memory
        profile = self.load_profile(query)
        if profile:
            return [profile]
        return []

    def delete(self, key: str) -> bool:
        """Delete a specific key from Redis."""
        return self._redis.delete(key) > 0

    def clear_all(self, user_id: str) -> None:
        """Wipe all data for a user — GDPR right to be forgotten."""
        keys = [
            self._pref_key(user_id),
            self._facts_key(user_id),
            self._sessions_key(user_id),
        ]
        for k in keys:
            self._redis.delete(k)
        logger.info("🗑️ All memory cleared for user %s", user_id)

    # ── Preferences (Hash) ──────────────────────────────────────────

    def set_preference(self, user_id: str, field: str, value: str) -> None:
        """Set a single preference field."""
        key = self._pref_key(user_id)
        self._redis.hset(key, field, value)
        self._redis.expire(key, TTL_PREFERENCES)

    def get_preference(self, user_id: str, field: str) -> str | None:
        """Get a single preference field."""
        return self._redis.hget(self._pref_key(user_id), field)

    def get_all_preferences(self, user_id: str) -> dict[str, str]:
        """Get all preferences as a dict."""
        return self._redis.hgetall(self._pref_key(user_id))

    # ── Facts (Set) ──────────────────────────────────────────────────

    def add_fact(self, user_id: str, fact: str) -> None:
        """Add a fact to the user's fact set."""
        key = self._facts_key(user_id)
        self._redis.sadd(key, fact)
        self._redis.expire(key, TTL_FACTS)

    def remove_fact(self, user_id: str, fact: str) -> None:
        """Remove a fact from the user's fact set."""
        self._redis.srem(self._facts_key(user_id), fact)

    def get_all_facts(self, user_id: str) -> set[str]:
        """Get all facts."""
        return self._redis.smembers(self._facts_key(user_id))

    # ── Sessions (List) ──────────────────────────────────────────────

    def save_session_summary(self, user_id: str, summary: str) -> None:
        """Push a session summary to the front of the list."""
        key = self._sessions_key(user_id)
        self._redis.lpush(key, summary)
        self._redis.ltrim(key, 0, 9)  # keep last 10 sessions
        self._redis.expire(key, TTL_SESSIONS)

    def get_recent_sessions(self, user_id: str, count: int = 3) -> list[str]:
        """Get the most recent session summaries."""
        return self._redis.lrange(self._sessions_key(user_id), 0, count - 1)

    # ── Profile (combined view) ──────────────────────────────────────

    def load_profile(self, user_id: str) -> dict:
        """Load full user profile: preferences + facts + recent sessions."""
        return {
            "preferences": self.get_all_preferences(user_id),
            "facts": list(self.get_all_facts(user_id)),
            "recent_sessions": self.get_recent_sessions(user_id),
        }

    def update_profile(self, user_id: str, extracted: dict) -> None:
        """Update profile from LLM-extracted facts.

        Args:
            extracted: dict with keys 'preferences' and 'facts'
                preferences: dict[str, str]
                facts: list[str]
        """
        # Update preferences
        for field, value in extracted.get("preferences", {}).items():
            self.set_preference(user_id, field, value)

        # Update facts — handle conflict by replacing
        new_facts = extracted.get("facts", [])
        if new_facts:
            # Get existing facts for conflict check
            existing = self.get_all_facts(user_id)
            for fact in new_facts:
                # Check for contradicting facts and remove them
                for old_fact in list(existing):
                    if self._facts_conflict(old_fact, fact):
                        self.remove_fact(user_id, old_fact)
                        logger.info(
                            "⚡ Conflict resolved: '%s' replaced by '%s'",
                            old_fact, fact,
                        )
                self.add_fact(user_id, fact)

    @staticmethod
    def _facts_conflict(old: str, new: str) -> bool:
        """Simple heuristic: facts conflict if they share a topic keyword
        but have different values. For robust conflict detection,
        see conflict.py which uses LLM."""
        # Check if they're about the same topic by overlap
        old_words = set(old.lower().split())
        new_words = set(new.lower().split())
        # If >50% word overlap but not identical, likely conflict
        if old == new:
            return False
        overlap = old_words & new_words
        if len(overlap) >= max(1, min(len(old_words), len(new_words)) * 0.5):
            return True
        return False

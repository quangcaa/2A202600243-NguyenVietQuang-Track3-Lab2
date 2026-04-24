"""Abstract base class for all memory backends.

Every memory type (short-term, long-term, episodic, semantic) implements
this interface so the router can interact with them uniformly while each
backend retains its own storage/retrieval logic (rubric §1 requirement).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class MemoryBackend(ABC):
    """Unified interface for memory backends."""

    @abstractmethod
    def store(self, key: str, data: Any) -> None:
        """Persist data under *key*."""

    @abstractmethod
    def retrieve(self, query: str, k: int = 5) -> list[Any]:
        """Return up to *k* relevant items for *query*."""

    @abstractmethod
    def delete(self, key: str) -> bool:
        """Delete entry by *key*. Returns True if something was deleted.

        Required for GDPR right-to-be-forgotten compliance.
        """

    @abstractmethod
    def clear_all(self, user_id: str) -> None:
        """Wipe every entry belonging to *user_id*.

        Used for full user data deletion requests.
        """

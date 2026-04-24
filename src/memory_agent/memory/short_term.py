"""Short-term memory — Sliding Window with Summary.

Strategy: System + Summary + Last K turns
- Buffer all messages
- When buffer > SLIDING_WINDOW_K turns, summarize oldest via LLM
- Keep summary + recent K messages
- Token budget: 10% of context window
"""

from __future__ import annotations

import tiktoken
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
from openai import OpenAI

from ..config import (
    OPENAI_API_KEY,
    OPENAI_MODEL,
    SHORT_TERM_BUDGET,
    SLIDING_WINDOW_K,
    SUMMARY_TRIGGER_TURNS,
)
from .base import MemoryBackend


def _count_tokens(text: str, model: str = "gpt-4o-mini") -> int:
    """Count tokens using tiktoken — more accurate than word count (bonus)."""
    try:
        enc = tiktoken.encoding_for_model(model)
    except KeyError:
        enc = tiktoken.get_encoding("cl100k_base")
    return len(enc.encode(text))


def _messages_to_text(messages: list[BaseMessage]) -> str:
    """Serialize messages to plain text for token counting."""
    lines = []
    for m in messages:
        role = m.type if hasattr(m, "type") else "unknown"
        lines.append(f"{role}: {m.content}")
    return "\n".join(lines)


class ShortTermMemory(MemoryBackend):
    """Sliding-window conversation buffer with LLM summarization."""

    def __init__(self) -> None:
        self._client = OpenAI(api_key=OPENAI_API_KEY)
        self._summary: str = ""

    # ── MemoryBackend interface ──────────────────────────────────────

    def store(self, key: str, data: list[BaseMessage]) -> None:
        """Not used directly — messages are managed via trim()."""
        pass

    def retrieve(self, query: str, k: int = 5) -> list[str]:
        """Return the current summary (if any)."""
        if self._summary:
            return [self._summary]
        return []

    def delete(self, key: str) -> bool:
        self._summary = ""
        return True

    def clear_all(self, user_id: str) -> None:
        self._summary = ""

    # ── Core logic ───────────────────────────────────────────────────

    @property
    def summary(self) -> str:
        return self._summary

    @summary.setter
    def summary(self, value: str) -> None:
        self._summary = value

    def trim(self, messages: list[BaseMessage]) -> tuple[list[BaseMessage], str]:
        """Trim messages to fit within token budget.

        Returns:
            (trimmed_messages, updated_summary)
        """
        # Count user + assistant messages only (skip system)
        conv_messages = [m for m in messages if not isinstance(m, SystemMessage)]

        if len(conv_messages) <= SLIDING_WINDOW_K:
            return messages, self._summary

        # Need to summarize — take oldest messages beyond the window
        to_summarize = conv_messages[:-SLIDING_WINDOW_K]
        to_keep = conv_messages[-SLIDING_WINDOW_K:]

        # Build summarization prompt
        old_text = _messages_to_text(to_summarize)
        existing = f"Previous summary:\n{self._summary}\n\n" if self._summary else ""

        resp = self._client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a conversation summarizer. Create a concise summary "
                        "that preserves all key facts, user preferences, and decisions. "
                        "Keep it under 200 words."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"{existing}Summarize this conversation segment:\n\n{old_text}"
                    ),
                },
            ],
            max_tokens=300,
            temperature=0,
        )

        self._summary = resp.choices[0].message.content.strip()

        # Return system messages + kept messages
        system_msgs = [m for m in messages if isinstance(m, SystemMessage)]
        return system_msgs + to_keep, self._summary

    def get_token_count(self, messages: list[BaseMessage]) -> int:
        """Return token count for the given messages."""
        text = _messages_to_text(messages)
        return _count_tokens(text)

    def is_over_budget(self, messages: list[BaseMessage]) -> bool:
        """Check if messages exceed the short-term token budget."""
        return self.get_token_count(messages) > SHORT_TERM_BUDGET

"""Conflict resolution — recency wins.

Rubric §3: Nếu user sửa fact cũ, fact mới được ưu tiên.
Mandatory test: "dị ứng sữa bò" → "dị ứng đậu nành" → profile = đậu nành.
"""

from __future__ import annotations

import logging

from openai import OpenAI

from .config import OPENAI_API_KEY, OPENAI_MODEL
from .prompts import CONFLICT_CHECK_PROMPT

logger = logging.getLogger(__name__)


def check_conflict_llm(old_fact: str, new_fact: str) -> bool:
    """Use LLM to determine if two facts conflict.

    Returns True if they conflict (same topic, contradictory info).
    """
    client = OpenAI(api_key=OPENAI_API_KEY)

    try:
        resp = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": CONFLICT_CHECK_PROMPT.format(
                        old_fact=old_fact, new_fact=new_fact,
                    ),
                },
            ],
            max_tokens=10,
            temperature=0,
        )
        answer = resp.choices[0].message.content.strip().upper()
        is_conflict = "CONFLICT" in answer and "NO_CONFLICT" not in answer
        if is_conflict:
            logger.info("⚡ Conflict detected: '%s' vs '%s'", old_fact, new_fact)
        return is_conflict
    except Exception as e:
        logger.warning("⚠️ Conflict check failed: %s — using heuristic", e)
        return _heuristic_conflict(old_fact, new_fact)


def _heuristic_conflict(old: str, new: str) -> bool:
    """Fallback heuristic when LLM is unavailable."""
    old_words = set(old.lower().split())
    new_words = set(new.lower().split())
    if old == new:
        return False
    overlap = old_words & new_words
    threshold = max(1, min(len(old_words), len(new_words)) * 0.4)
    return len(overlap) >= threshold


def resolve_conflicts(
    existing_facts: list[str],
    new_facts: list[str],
    use_llm: bool = True,
) -> tuple[list[str], list[str]]:
    """Resolve conflicts between existing and new facts.

    Returns:
        (facts_to_remove, facts_to_add)
    """
    to_remove = []
    to_add = []

    for new_fact in new_facts:
        conflicting = False
        for old_fact in existing_facts:
            if use_llm:
                is_conflict = check_conflict_llm(old_fact, new_fact)
            else:
                is_conflict = _heuristic_conflict(old_fact, new_fact)

            if is_conflict:
                to_remove.append(old_fact)
                conflicting = True
                logger.info(
                    "⚡ Conflict resolved — removing: '%s', keeping: '%s'",
                    old_fact, new_fact,
                )

        to_add.append(new_fact)

    return to_remove, to_add

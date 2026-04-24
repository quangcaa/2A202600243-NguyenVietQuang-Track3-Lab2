"""LLM-based fact extraction with structured output + error handling.

Bonus: LLM-based extraction có parse/error handling (+2 points).
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from openai import OpenAI

from .config import OPENAI_API_KEY, OPENAI_MODEL
from .prompts import EXTRACTION_PROMPT

logger = logging.getLogger(__name__)


def extract_facts_from_conversation(
    messages: list[dict[str, str]],
    max_retries: int = 2,
) -> dict:
    """Extract user preferences, facts, and episode from conversation.

    Uses LLM with structured output parsing and retry on failure.

    Returns:
        dict with keys: preferences, facts, episode
    """
    client = OpenAI(api_key=OPENAI_API_KEY)

    # Build conversation text
    conv_text = "\n".join(
        f"{m.get('role', 'unknown')}: {m.get('content', '')}"
        for m in messages
    )

    prompt = EXTRACTION_PROMPT.format(conversation=conv_text)

    for attempt in range(max_retries + 1):
        try:
            resp = client.chat.completions.create(
                model=OPENAI_MODEL,
                messages=[
                    {"role": "system", "content": "You extract structured information from conversations. Always return valid JSON."},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=500,
                temperature=0,
            )

            raw = resp.choices[0].message.content.strip()
            parsed = _parse_json_response(raw)

            # Validate structure
            validated = _validate_extraction(parsed)
            logger.info(
                "✅ Extraction success (attempt %d): %d prefs, %d facts",
                attempt + 1,
                len(validated.get("preferences", {})),
                len(validated.get("facts", [])),
            )
            return validated

        except json.JSONDecodeError as e:
            logger.warning(
                "⚠️ JSON parse error (attempt %d/%d): %s",
                attempt + 1, max_retries + 1, e,
            )
            if attempt == max_retries:
                logger.error("❌ All extraction attempts failed")
                return _empty_extraction()

        except Exception as e:
            logger.warning(
                "⚠️ Extraction error (attempt %d/%d): %s",
                attempt + 1, max_retries + 1, e,
            )
            if attempt == max_retries:
                logger.error("❌ All extraction attempts failed")
                return _empty_extraction()

    return _empty_extraction()


def _parse_json_response(raw: str) -> dict:
    """Parse JSON from LLM response, handling markdown code blocks."""
    # Remove markdown code fences if present
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        # Remove first and last lines (```json and ```)
        lines = cleaned.split("\n")
        cleaned = "\n".join(lines[1:-1])

    # Try direct parse
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    # Try to find JSON object in the text
    match = re.search(r"\{[\s\S]*\}", cleaned)
    if match:
        return json.loads(match.group())

    raise json.JSONDecodeError("No valid JSON found", cleaned, 0)


def _validate_extraction(data: dict) -> dict:
    """Validate and normalize extraction output."""
    result = {
        "preferences": {},
        "facts": [],
        "episode": {
            "task": "",
            "trajectory": "",
            "outcome": "",
            "reflection": "",
        },
    }

    # Preferences
    prefs = data.get("preferences", {})
    if isinstance(prefs, dict):
        result["preferences"] = {
            str(k): str(v) for k, v in prefs.items() if v
        }

    # Facts
    facts = data.get("facts", [])
    if isinstance(facts, list):
        result["facts"] = [str(f) for f in facts if f]

    # Episode
    episode = data.get("episode", {})
    if isinstance(episode, dict):
        for field in ("task", "trajectory", "outcome", "reflection"):
            val = episode.get(field, "")
            result["episode"][field] = str(val) if val else ""

    return result


def _empty_extraction() -> dict:
    """Return empty extraction result."""
    return {
        "preferences": {},
        "facts": [],
        "episode": {
            "task": "",
            "trajectory": "",
            "outcome": "",
            "reflection": "",
        },
    }

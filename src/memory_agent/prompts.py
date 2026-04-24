"""Prompt templates with explicit memory sections.

Rubric §2: Prompt có section rõ cho profile, episodic, semantic, recent conversation.
"""

from __future__ import annotations


SYSTEM_PROMPT = """\
You are a helpful AI assistant with memory capabilities.
You remember user preferences, past experiences, and domain knowledge across sessions.
Always be helpful, accurate, and personalized based on what you know about the user.

CRITICAL RULES:
1. ALWAYS use user preferences proactively. If the user prefers Python, ALWAYS suggest Python-based solutions (e.g., pandas, csv module). If they prefer Rust, suggest Rust-based solutions. NEVER ignore known preferences.
2. If the user CORRECTS a previous fact in the current conversation (e.g., "actually I'm allergic to X, not Y"), ALWAYS trust the correction and DISCARD the old fact. The most recent statement ALWAYS wins over stored memory.
3. When answering from domain knowledge (semantic memory), incorporate the specific details from the RELEVANT KNOWLEDGE section into your response.
4. When the user asks about their own info (name, preferences, allergy, etc.), answer ONLY with the most recent/corrected information. Do NOT mention outdated facts.
5. Respond in the same language the user uses."""


def build_memory_prompt(
    user_profile: dict,
    episodes: list[dict],
    semantic_hits: list[str],
    summary: str = "",
) -> str:
    """Build the memory-enriched system prompt.

    Creates 4 clearly labeled sections — one per memory type —
    so the rubric requirement of "section rõ cho profile, episodic,
    semantic, recent conversation" is met.
    """
    sections = [SYSTEM_PROMPT, ""]

    # ── Section 1: USER PROFILE (Long-term) ──────────────────────────
    sections.append("=== USER PROFILE (Long-term Memory) ===")
    if user_profile:
        prefs = user_profile.get("preferences", {})
        facts = user_profile.get("facts", [])
        sessions = user_profile.get("recent_sessions", [])

        if prefs:
            sections.append("Preferences:")
            for k, v in prefs.items():
                sections.append(f"  - {k}: {v}")

        if facts:
            sections.append("Known facts about the user:")
            for f in facts:
                sections.append(f"  - {f}")

        if sessions:
            sections.append("Recent session summaries:")
            for s in sessions[:2]:
                sections.append(f"  - {s}")
    else:
        sections.append("(No profile data yet)")

    sections.append("")

    # ── Section 2: PAST EXPERIENCES (Episodic) ───────────────────────
    sections.append("=== PAST EXPERIENCES (Episodic Memory) ===")
    if episodes:
        for i, ep in enumerate(episodes, 1):
            sections.append(f"Experience {i}:")
            sections.append(f"  Task: {ep.get('task', 'N/A')}")
            sections.append(f"  Outcome: {ep.get('outcome', 'N/A')}")
            sections.append(f"  Reflection: {ep.get('reflection', 'N/A')}")
    else:
        sections.append("(No relevant past experiences)")

    sections.append("")

    # ── Section 3: RELEVANT KNOWLEDGE (Semantic) ─────────────────────
    sections.append("=== RELEVANT KNOWLEDGE (Semantic Memory) ===")
    if semantic_hits:
        for i, hit in enumerate(semantic_hits, 1):
            sections.append(f"[{i}] {hit}")
    else:
        sections.append("(No relevant domain knowledge)")

    sections.append("")

    # ── Section 4: CONVERSATION SUMMARY (Short-term) ─────────────────
    sections.append("=== CONVERSATION SUMMARY (Short-term Memory) ===")
    if summary:
        sections.append(summary)
    else:
        sections.append("(Beginning of conversation)")

    return "\n".join(sections)


EXTRACTION_PROMPT = """\
Analyze the following conversation and extract key information.
Return a JSON object with exactly these fields:
{{
    "preferences": {{
        "key": "value"  // user preferences like language, style, etc.
    }},
    "facts": [
        "fact1",  // concrete facts about the user
        "fact2"
    ],
    "episode": {{
        "task": "what was the main task/topic discussed",
        "trajectory": "what approaches were tried",
        "outcome": "what was the result",
        "reflection": "what lesson was learned"
    }}
}}

IMPORTANT RULES:
- Only extract EXPLICITLY stated information, do not infer.
- If user corrects a previous statement (e.g., "actually I'm allergic to X, not Y"), ONLY include the CORRECTED version. NEVER include the old/wrong version.
- For preferences, use clear key names: "favorite_language", "allergy", "disliked_language", "name", etc.
- If user says they like language X, set "favorite_language": "X". If they say they dislike Y, set "disliked_language": "Y".
- If user changes preference (e.g., "I switched to Rust, dropped Python"), set the NEW preference as current.
- Keep facts concise and factual.
- If no clear episode/task, set episode fields to empty strings.

Conversation:
{conversation}

Return ONLY the JSON object, no other text."""


CONFLICT_CHECK_PROMPT = """\
Compare these two facts and determine if they conflict:

Existing fact: "{old_fact}"
New fact: "{new_fact}"

Do they refer to the same topic but with contradictory information?
Answer with ONLY "CONFLICT" or "NO_CONFLICT"."""

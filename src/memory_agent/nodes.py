"""LangGraph nodes — the building blocks of the agent workflow.

Nodes:
1. load_memory    — read all 4 memory types at conversation start
2. route_memory   — retrieve relevant memory based on query
3. build_prompt   — inject memory into system prompt (4 sections)
4. chat_llm       — call OpenAI with enriched context
5. trim_context   — auto-trim when near token limit
6. extract_and_save — extract facts + save memory at conversation end
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from openai import OpenAI

from .config import OPENAI_API_KEY, OPENAI_MODEL, TOTAL_MEMORY_BUDGET
from .extraction import extract_facts_from_conversation
from .memory.router import MemoryRouter
from .prompts import build_memory_prompt
from .state import MemoryState

logger = logging.getLogger(__name__)


def load_memory(state: MemoryState, *, router: MemoryRouter) -> dict:
    """Node 1: Load memory from all backends at conversation start."""
    memory_data = router.retrieve_memory(state)
    return {
        "user_profile": memory_data["user_profile"],
        "episodes": memory_data["episodes"],
        "semantic_hits": memory_data["semantic_hits"],
        "summary": memory_data.get("summary", ""),
        "memory_budget": TOTAL_MEMORY_BUDGET,
    }


def build_prompt(state: MemoryState) -> dict:
    """Node 2: Build system prompt with 4 memory sections injected."""
    prompt_text = build_memory_prompt(
        user_profile=state.get("user_profile", {}),
        episodes=state.get("episodes", []),
        semantic_hits=state.get("semantic_hits", []),
        summary=state.get("summary", ""),
    )

    # Replace or prepend system message
    messages = list(state.get("messages", []))
    # Remove old system messages
    messages = [m for m in messages if not isinstance(m, SystemMessage)]
    # Add new system message at the front
    messages.insert(0, SystemMessage(content=prompt_text))

    return {"messages": messages}


def chat_llm(state: MemoryState) -> dict:
    """Node 3: Call OpenAI with the full context."""
    client = OpenAI(api_key=OPENAI_API_KEY)

    # Convert LangChain messages to OpenAI format
    openai_messages = []
    for m in state["messages"]:
        if isinstance(m, SystemMessage):
            openai_messages.append({"role": "system", "content": m.content})
        elif isinstance(m, HumanMessage):
            openai_messages.append({"role": "user", "content": m.content})
        elif isinstance(m, AIMessage):
            openai_messages.append({"role": "assistant", "content": m.content})

    resp = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=openai_messages,
        max_tokens=512,
        temperature=0.7,
    )

    reply = resp.choices[0].message.content.strip()
    logger.info("🤖 Agent response: %s", reply[:100])

    return {"messages": [AIMessage(content=reply)]}


def trim_context(state: MemoryState, *, router: MemoryRouter) -> dict:
    """Node 4: Trim messages if over token budget (priority-based eviction)."""
    messages = list(state.get("messages", []))
    trimmed, new_summary = router.short_term.trim(messages)
    return {
        "messages": trimmed,
        "summary": new_summary,
    }


def extract_and_save(state: MemoryState, *, router: MemoryRouter) -> dict:
    """Node 5: Extract facts from conversation and save to all backends.

    Only called at end of conversation (not mid-conversation).
    """
    messages = state.get("messages", [])

    # Convert to plain dicts for extraction
    plain_messages = []
    for m in messages:
        if isinstance(m, SystemMessage):
            continue  # skip system prompt
        role = "user" if isinstance(m, HumanMessage) else "assistant"
        plain_messages.append({"role": role, "content": m.content})

    if not plain_messages:
        return {}

    # Extract facts using LLM
    extracted = extract_facts_from_conversation(plain_messages)

    # Save via router
    episode = extracted.get("episode", {})
    episode_data = None
    if episode.get("task"):
        episode_data = episode

    router.save_memory(state, extracted, episode_data)

    return {
        "user_profile": router.long_term.load_profile(
            state.get("user_id", "default")
        ),
    }

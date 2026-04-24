"""LangGraph workflow definition — the agent graph.

Graph flow:
    START → load_memory → build_prompt → chat_llm → END

For multi-turn: the caller invokes the graph per turn, managing the
conversation loop externally. extract_and_save is called explicitly
at end-of-conversation.
"""

from __future__ import annotations

import logging
from functools import partial

from langgraph.graph import END, START, StateGraph

from .config import (
    CHROMA_PERSIST_DIR,
    CHROMA_COLLECTION,
    EPISODIC_LOG_PATH,
    REDIS_URL,
    DOMAIN_KNOWLEDGE_DIR,
)
from .memory.short_term import ShortTermMemory
from .memory.long_term import LongTermMemory
from .memory.episodic import EpisodicMemory
from .memory.semantic import SemanticMemory
from .memory.router import MemoryRouter
from .nodes import (
    load_memory,
    build_prompt,
    chat_llm,
    trim_context,
    extract_and_save,
)
from .state import MemoryState

logger = logging.getLogger(__name__)


def create_memory_agent(
    redis_url: str = REDIS_URL,
    chroma_dir: str = CHROMA_PERSIST_DIR,
    episodic_path: str = EPISODIC_LOG_PATH,
    load_domain_knowledge: bool = True,
) -> tuple[StateGraph, MemoryRouter]:
    """Build and compile the LangGraph agent with all 4 memory backends.

    Returns:
        (compiled_graph, router) — router is exposed for direct memory ops
    """
    # ── Initialize backends ──────────────────────────────────────────
    short_term = ShortTermMemory()
    long_term = LongTermMemory(redis_url=redis_url)
    episodic = EpisodicMemory(log_path=episodic_path)
    semantic = SemanticMemory(
        persist_dir=chroma_dir,
        collection_name=CHROMA_COLLECTION,
    )

    # Load domain knowledge into semantic memory (skip if already loaded)
    if load_domain_knowledge and semantic.get_collection_count() == 0:
        count = semantic.load_documents(DOMAIN_KNOWLEDGE_DIR)
        logger.info("📚 Loaded %d domain knowledge chunks", count)
    else:
        logger.info("📚 ChromaDB already has %d docs — skipping reload", semantic.get_collection_count())

    # ── Create router ────────────────────────────────────────────────
    router = MemoryRouter(
        short_term=short_term,
        long_term=long_term,
        episodic=episodic,
        semantic=semantic,
    )

    # ── Build graph ──────────────────────────────────────────────────
    graph = StateGraph(MemoryState)

    # Add nodes with router bound via partial
    graph.add_node("load_memory", partial(load_memory, router=router))
    graph.add_node("build_prompt", build_prompt)
    graph.add_node("chat_llm", chat_llm)
    graph.add_node("trim_context", partial(trim_context, router=router))

    # Add edges: linear flow per turn
    graph.add_edge(START, "load_memory")
    graph.add_edge("load_memory", "build_prompt")
    graph.add_edge("build_prompt", "chat_llm")
    graph.add_edge("chat_llm", "trim_context")
    graph.add_edge("trim_context", END)

    compiled = graph.compile()
    logger.info("✅ LangGraph agent compiled successfully")

    return compiled, router


class MemoryAgent:
    """High-level wrapper around the LangGraph agent for easy usage."""

    def __init__(
        self,
        user_id: str = "default",
        redis_url: str = REDIS_URL,
        load_domain_knowledge: bool = True,
    ) -> None:
        self.user_id = user_id
        self.graph, self.router = create_memory_agent(
            redis_url=redis_url,
            load_domain_knowledge=load_domain_knowledge,
        )
        self._state: MemoryState = {
            "messages": [],
            "user_id": user_id,
            "user_profile": {},
            "episodes": [],
            "semantic_hits": [],
            "memory_budget": 0,
            "summary": "",
        }

    def chat(self, user_message: str) -> str:
        """Send a message and get a response.

        Runs the full graph per turn.
        """
        from langchain_core.messages import HumanMessage

        # Add user message
        self._state["messages"].append(HumanMessage(content=user_message))

        # Run graph
        result = self.graph.invoke(self._state)

        # Update state
        self._state = result

        # Return last AI message
        for m in reversed(result["messages"]):
            if hasattr(m, "type") and m.type == "ai":
                return m.content
            if isinstance(m, dict) and m.get("role") == "assistant":
                return m["content"]

        return "(no response)"

    def end_session(self) -> dict:
        """End the conversation — extract facts and save memory."""
        result = extract_and_save(self._state, router=self.router)
        self._state.update(result)

        # Get summary for session log
        summary = self._state.get("summary", "")
        if not summary and self._state.get("messages"):
            # Generate a quick summary
            from .memory.short_term import _messages_to_text
            msg_text = _messages_to_text(self._state["messages"][-6:])
            summary = msg_text[:200]

        self.router.short_term.summary = ""
        return {
            "user_profile": self._state.get("user_profile", {}),
            "summary": summary,
        }

    def new_session(self) -> None:
        """Start a new session — clear short-term, keep long-term."""
        self._state["messages"] = []
        self._state["summary"] = ""
        self._state["episodes"] = []
        self._state["semantic_hits"] = []
        self.router.short_term.summary = ""

    def get_profile(self) -> dict:
        """Get current user profile from Redis."""
        return self.router.long_term.load_profile(self.user_id)

    def delete_all_data(self) -> None:
        """GDPR: Delete all user data."""
        self.router.delete_all_user_data(self.user_id)

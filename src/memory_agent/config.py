"""Configuration constants for the Multi-Memory Agent."""

import os
from dotenv import load_dotenv

load_dotenv()

# ── LLM ──────────────────────────────────────────────────────────────
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")
EMBEDDING_MODEL = "text-embedding-3-small"

# ── Token Budgets ────────────────────────────────────────────────────
# Based on slide: memory should occupy ≤20% of context window
CONTEXT_WINDOW_TOKENS = 128_000  # gpt-4o-mini context window
SHORT_TERM_BUDGET_PCT = 0.10     # 10% for short-term
LONG_TERM_BUDGET_PCT = 0.04      # 4%  for long-term profile
EPISODIC_BUDGET_PCT = 0.03       # 3%  for episodic
SEMANTIC_BUDGET_PCT = 0.03       # 3%  for semantic

SHORT_TERM_BUDGET = int(CONTEXT_WINDOW_TOKENS * SHORT_TERM_BUDGET_PCT)
LONG_TERM_BUDGET = int(CONTEXT_WINDOW_TOKENS * LONG_TERM_BUDGET_PCT)
EPISODIC_BUDGET = int(CONTEXT_WINDOW_TOKENS * EPISODIC_BUDGET_PCT)
SEMANTIC_BUDGET = int(CONTEXT_WINDOW_TOKENS * SEMANTIC_BUDGET_PCT)
TOTAL_MEMORY_BUDGET = SHORT_TERM_BUDGET + LONG_TERM_BUDGET + EPISODIC_BUDGET + SEMANTIC_BUDGET

# Sliding window: keep last K turns before summarizing
SLIDING_WINDOW_K = 10
SUMMARY_TRIGGER_TURNS = 8  # summarize when buffer exceeds this

# ── Redis / Long-term ────────────────────────────────────────────────
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
TTL_PREFERENCES = 90 * 24 * 3600   # 90 days
TTL_FACTS = 30 * 24 * 3600         # 30 days
TTL_SESSIONS = 7 * 24 * 3600       # 7 days

# ── ChromaDB / Semantic ──────────────────────────────────────────────
CHROMA_PERSIST_DIR = os.getenv("CHROMA_PERSIST_DIR", "./data/chroma_db")
CHROMA_COLLECTION = "domain_knowledge"
SEMANTIC_TOP_K = 5

# ── Episodic ─────────────────────────────────────────────────────────
EPISODIC_LOG_PATH = os.getenv("EPISODIC_LOG_PATH", "./data/episodic_log.json")
EPISODIC_MAX_EPISODES = 100
EPISODIC_TOP_K = 3
EPISODIC_DECAY_RATE = 0.95  # importance decay per day

# ── Paths ────────────────────────────────────────────────────────────
DOMAIN_KNOWLEDGE_DIR = "./data/domain_knowledge"

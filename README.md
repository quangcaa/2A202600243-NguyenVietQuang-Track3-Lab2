# Lab 17 — Multi-Memory Agent with LangGraph

**Course:** AICB Phase 2 Track 3 — Agent Nâng Cao  
**Student:** Nguyen Viet Quang (2A202600243)  
**Date:** 2026-04-24

## Overview

AI Agent với **full memory stack** gồm 4 loại memory, sử dụng LangGraph để quản lý workflow. Agent có khả năng:
- **Nhớ** user preferences qua sessions (long-term / Redis)
- **Học** từ past experiences (episodic / JSON)
- **Retrieve** domain knowledge (semantic / ChromaDB)
- **Quản lý** context window hiệu quả (short-term / sliding window)

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                   LangGraph Agent                    │
│                                                      │
│  START → load_memory → build_prompt → chat_llm       │
│            → trim_context → END                      │
│                                                      │
│  End of session: extract_and_save                    │
└───────┬──────────┬──────────┬──────────┬─────────────┘
        │          │          │          │
   Short-term  Long-term  Episodic  Semantic
   (Buffer)    (Redis)    (JSON)    (ChromaDB)
```

## Memory Types

| Type | Backend | Purpose | TTL |
|------|---------|---------|-----|
| Short-term | Sliding window + LLM summary | Conversation context | Session |
| Long-term | Redis (Docker) | User preferences, facts | 7-90 days |
| Episodic | JSON file | Past experiences & lessons | Importance decay |
| Semantic | ChromaDB + OpenAI embeddings | Domain knowledge | Persistent |

## Quick Start

### Prerequisites

- Python 3.11+
- Docker Desktop
- OpenAI API key

### Setup

```bash
# 1. Clone and enter directory
cd 2A202600243-NguyenVietQuang-Track3-Lab2

# 2. Create virtual environment
python -m venv .venv
.venv\Scripts\activate  # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Start Redis
docker-compose up -d

# 5. Configure environment
copy .env.example .env
# Edit .env and add your OPENAI_API_KEY
```

### Run Demo

```bash
# 3-session demo
python run_agent.py

# Interactive mode
python run_agent.py --interactive
```

### Run Benchmark

```bash
python run_benchmark.py
```

## Project Structure

```
├── src/memory_agent/
│   ├── state.py          # MemoryState TypedDict
│   ├── config.py         # Token budgets, TTLs
│   ├── graph.py          # LangGraph workflow
│   ├── nodes.py          # Graph nodes
│   ├── prompts.py        # Prompt templates (4 memory sections)
│   ├── extraction.py     # LLM fact extraction + error handling
│   ├── conflict.py       # Conflict resolution (recency wins)
│   └── memory/
│       ├── base.py       # Abstract MemoryBackend
│       ├── short_term.py # Sliding window buffer
│       ├── long_term.py  # Redis persistent store
│       ├── episodic.py   # JSON episodic log
│       ├── semantic.py   # ChromaDB vector store
│       └── router.py     # Memory router
├── data/
│   ├── conversations.json     # 10 benchmark conversations
│   └── domain_knowledge/      # Seed documents for semantic memory
├── run_agent.py               # Interactive demo
├── run_benchmark.py           # Benchmark runner
├── BENCHMARK.md               # Benchmark results
└── REFLECTION.md              # Privacy & limitations reflection
```

## Benchmark Results

See [BENCHMARK.md](BENCHMARK.md) for detailed results comparing agent with/without memory across 10 multi-turn conversations covering:
- Profile recall (2 conversations)
- Conflict update (2 conversations)
- Episodic recall (2 conversations)
- Semantic retrieval (2 conversations)
- Token budget / trim (2 conversations)

## Key Design Decisions

1. **Sliding window** for short-term (not pure buffer) — best tradeoff per slide
2. **Recency wins** for conflict resolution — user corrections always take priority
3. **Priority-based eviction**: short-term > long-term > episodic > semantic
4. **tiktoken** for accurate token counting (not word count)
5. **Persist only at task completion** — avoid inconsistent state

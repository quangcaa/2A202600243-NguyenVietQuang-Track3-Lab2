"""Semantic memory — ChromaDB vector store.

- Encode domain knowledge → embeddings → ChromaDB
- Query = task description → cosine similarity → top-k chunks
- Agent discovers new facts → add to DB with metadata
- Metadata: (source, confidence, timestamp)
"""

from __future__ import annotations

import logging
import os
import time
from datetime import datetime
from typing import Any

import chromadb
from openai import OpenAI

from ..config import (
    OPENAI_API_KEY,
    EMBEDDING_MODEL,
    CHROMA_PERSIST_DIR,
    CHROMA_COLLECTION,
    SEMANTIC_TOP_K,
)
from .base import MemoryBackend

logger = logging.getLogger(__name__)


class SemanticMemory(MemoryBackend):
    """ChromaDB-backed semantic memory with OpenAI embeddings."""

    def __init__(
        self,
        persist_dir: str = CHROMA_PERSIST_DIR,
        collection_name: str = CHROMA_COLLECTION,
    ) -> None:
        os.makedirs(persist_dir, exist_ok=True)
        self._client = chromadb.PersistentClient(path=persist_dir)
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        self._openai = OpenAI(api_key=OPENAI_API_KEY)
        logger.info(
            "✅ ChromaDB ready — collection '%s' (%d docs)",
            collection_name,
            self._collection.count(),
        )

    # ── Embedding ────────────────────────────────────────────────────

    def _embed(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings via OpenAI."""
        resp = self._openai.embeddings.create(
            model=EMBEDDING_MODEL,
            input=texts,
        )
        return [d.embedding for d in resp.data]

    # ── MemoryBackend interface ──────────────────────────────────────

    def store(self, key: str, data: Any) -> None:
        """Store a document chunk.

        Args:
            key: unique document id
            data: dict with 'text', and optional 'source', 'confidence'
        """
        text = data if isinstance(data, str) else data.get("text", str(data))
        metadata = {
            "source": data.get("source", "agent") if isinstance(data, dict) else "agent",
            "confidence": data.get("confidence", 1.0) if isinstance(data, dict) else 1.0,
            "timestamp": datetime.now().isoformat(),
        }

        embeddings = self._embed([text])
        self._collection.upsert(
            ids=[key],
            embeddings=embeddings,
            documents=[text],
            metadatas=[metadata],
        )
        logger.info("📚 Stored semantic doc: %s", key)

    def retrieve(self, query: str, k: int = SEMANTIC_TOP_K) -> list[str]:
        """Query ChromaDB for relevant documents."""
        if self._collection.count() == 0:
            return []

        embeddings = self._embed([query])
        results = self._collection.query(
            query_embeddings=embeddings,
            n_results=min(k, self._collection.count()),
        )

        documents = results.get("documents", [[]])[0]
        return documents

    def delete(self, key: str) -> bool:
        """Delete document by id."""
        try:
            self._collection.delete(ids=[key])
            return True
        except Exception:
            return False

    def clear_all(self, user_id: str) -> None:
        """Clear all documents (note: ChromaDB doesn't filter by user easily,
        so we clear the whole collection for simplicity)."""
        # Get all IDs and delete
        all_data = self._collection.get()
        if all_data["ids"]:
            self._collection.delete(ids=all_data["ids"])
        logger.info("🗑️ Cleared all semantic memory")

    # ── Bulk loading ─────────────────────────────────────────────────

    def load_documents(self, directory: str) -> int:
        """Load all .md and .txt files from a directory into ChromaDB.

        Returns number of chunks stored.
        """
        count = 0
        if not os.path.exists(directory):
            logger.warning("Directory not found: %s", directory)
            return 0

        for fname in os.listdir(directory):
            if not fname.endswith((".md", ".txt")):
                continue

            fpath = os.path.join(directory, fname)
            with open(fpath, "r", encoding="utf-8") as f:
                content = f.read()

            # Split into chunks (~500 chars each)
            chunks = self._chunk_text(content, chunk_size=500, overlap=50)

            for i, chunk in enumerate(chunks):
                doc_id = f"{fname}_chunk_{i}"
                self.store(doc_id, {
                    "text": chunk,
                    "source": fname,
                    "confidence": 1.0,
                })
                count += 1

        logger.info("📚 Loaded %d chunks from %s", count, directory)
        return count

    @staticmethod
    def _chunk_text(
        text: str, chunk_size: int = 500, overlap: int = 50
    ) -> list[str]:
        """Split text into overlapping chunks."""
        chunks = []
        start = 0
        while start < len(text):
            end = start + chunk_size
            chunk = text[start:end]
            if chunk.strip():
                chunks.append(chunk.strip())
            start = end - overlap
        return chunks

    def get_collection_count(self) -> int:
        """Return number of documents in the collection."""
        return self._collection.count()

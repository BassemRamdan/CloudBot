"""ChromaDB persistent vector store for AWS documentation chunks."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import chromadb

from config.settings import get_settings
from rag.text_splitter import DocumentChunk


class ChromaVectorStore:
    """Manages persistent ChromaDB storage and similarity search."""

    COLLECTION_NAME = "cloudbot_aws_docs"

    def __init__(
        self,
        persist_directory: Optional[Path] = None,
        collection_name: str = COLLECTION_NAME,
    ) -> None:
        settings = get_settings()
        self.persist_directory = Path(persist_directory or settings.chroma_persist_directory)
        self.persist_directory.mkdir(parents=True, exist_ok=True)
        self.collection_name = collection_name
        self._client = chromadb.PersistentClient(path=str(self.persist_directory))
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def count(self) -> int:
        """Return the number of indexed chunks in the Chroma collection."""
        return self._collection.count()

    def upsert_chunks(self, chunks: List[DocumentChunk], embeddings: List[List[float]]) -> int:
        """Insert or update document chunks with their embeddings and metadata."""
        if not chunks:
            return 0
        self._collection.upsert(
            ids=[chunk.chunk_id for chunk in chunks],
            documents=[chunk.text for chunk in chunks],
            embeddings=embeddings,
            metadatas=[
                {
                    "source": chunk.source,
                    "title": chunk.title,
                    "chunk_index": chunk.chunk_index,
                }
                for chunk in chunks
            ],
        )
        return len(chunks)

    def query(self, query_embedding: List[float], top_k: int = 4) -> List[Dict[str, Any]]:
        """Query the vector store and return ranked results with metadata and scores."""
        total = self.count()
        if total == 0:
            return []

        n_results = max(1, min(top_k, total))
        raw = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            include=["documents", "metadatas", "distances"],
        )

        docs = (raw.get("documents") or [[]])[0]
        metas = (raw.get("metadatas") or [[]])[0]
        distances = (raw.get("distances") or [[]])[0]

        results: List[Dict[str, Any]] = []
        for text, meta, dist in zip(docs, metas, distances):
            similarity = max(0.0, round(1.0 - float(dist), 4))
            results.append(
                {
                    "content": text,
                    "source": (meta or {}).get("source", "unknown"),
                    "title": (meta or {}).get("title", "AWS Documentation"),
                    "chunk_index": (meta or {}).get("chunk_index", 0),
                    "relevance_score": similarity,
                }
            )
        return results

    def reset(self) -> None:
        """Delete and recreate the Chroma collection."""
        self._client.delete_collection(name=self.collection_name)
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

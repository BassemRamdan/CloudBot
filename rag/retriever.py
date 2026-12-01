"""Semantic RAG retrieval pipeline over AWS documentation."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from config.settings import Settings, get_settings
from rag.document_loader import DocumentLoader
from rag.embeddings import LocalEmbeddingModel
from rag.text_splitter import DocumentSplitter
from rag.vector_store import ChromaVectorStore
from utils.logger import get_logger

logger = get_logger("cloudbot.rag.retriever")


class AWSKnowledgeRetriever:
    """Indexes and retrieves AWS documentation context via local embeddings + ChromaDB."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        loader: Optional[DocumentLoader] = None,
        splitter: Optional[DocumentSplitter] = None,
        embedder: Optional[LocalEmbeddingModel] = None,
        vector_store: Optional[ChromaVectorStore] = None,
        docs_dir: Optional[Path] = None,
        persist_dir: Optional[Path] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.loader = loader or DocumentLoader(docs_dir or self.settings.knowledge_base_directory)
        self.splitter = splitter or DocumentSplitter(
            chunk_size=self.settings.chunk_size,
            chunk_overlap=self.settings.chunk_overlap,
        )
        self.embedder = embedder or LocalEmbeddingModel(self.settings.embedding_model_name)
        self.vector_store = vector_store or ChromaVectorStore(
            persist_directory=persist_dir or self.settings.chroma_persist_directory
        )

    def ensure_indexed(self, force_reindex: bool = False) -> int:
        """Index AWS documentation into ChromaDB if empty or when forced."""
        if force_reindex:
            self.vector_store.reset()
        elif self.vector_store.count() > 0:
            return self.vector_store.count()

        documents = self.loader.load_documents()
        if not documents:
            logger.warning("No AWS documentation files found in %s", self.loader.docs_dir)
            return 0

        chunks = self.splitter.split_documents(documents)
        if not chunks:
            return 0

        embeddings = self.embedder.embed_documents([chunk.text for chunk in chunks])
        indexed_count = self.vector_store.upsert_chunks(chunks, embeddings)
        logger.info(
            "Indexed %d chunks from %d AWS documentation files into ChromaDB.",
            indexed_count,
            len(documents),
        )
        return indexed_count

    def retrieve(self, query: str, top_k: Optional[int] = None) -> List[Dict[str, Any]]:
        """Retrieve the most semantically relevant AWS documentation chunks."""
        clean_query = (query or "").strip()
        if not clean_query:
            return []

        if self.vector_store.count() == 0:
            self.ensure_indexed()

        if self.vector_store.count() == 0:
            return []

        k = top_k or self.settings.rag_top_k
        query_vector = self.embedder.embed_query(clean_query)
        return self.vector_store.query(query_embedding=query_vector, top_k=k)

    @staticmethod
    def format_context_for_prompt(results: List[Dict[str, Any]]) -> str:
        """Format retrieved chunks with explicit source references for LLM injection."""
        if not results:
            return "No relevant AWS documentation was retrieved."
        sections = []
        for idx, item in enumerate(results, start=1):
            sections.append(
                f"[{idx}] Title: {item['title']} (Source: {item['source']}, "
                f"Score: {item['relevance_score']})\n{item['content']}"
            )
        return "\n\n---\n\n".join(sections)

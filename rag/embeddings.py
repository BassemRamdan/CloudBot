"""Local SentenceTransformers embedding provider (all-MiniLM-L6-v2)."""

from __future__ import annotations

from typing import Dict, List, Optional

from sentence_transformers import SentenceTransformer

from config.settings import get_settings
from utils.logger import get_logger

logger = get_logger("cloudbot.rag.embeddings")

_MODEL_CACHE: Dict[str, SentenceTransformer] = {}


class LocalEmbeddingModel:
    """Generates local dense embeddings using SentenceTransformers."""

    def __init__(self, model_name: Optional[str] = None) -> None:
        settings = get_settings()
        self.model_name = model_name or settings.embedding_model_name

    def _get_model(self) -> SentenceTransformer:
        """Lazily load and cache the SentenceTransformer model in memory."""
        if self.model_name not in _MODEL_CACHE:
            logger.info("Loading local embedding model '%s'...", self.model_name)
            try:
                _MODEL_CACHE[self.model_name] = SentenceTransformer(
                    self.model_name,
                    local_files_only=True,
                )
            except Exception:
                _MODEL_CACHE[self.model_name] = SentenceTransformer(self.model_name)
        return _MODEL_CACHE[self.model_name]

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """Encode a batch of document chunks into float vectors."""
        if not texts:
            return []
        model = self._get_model()
        vectors = model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
        return vectors.tolist()

    def embed_query(self, query: str) -> List[float]:
        """Encode a single search query into a float vector."""
        model = self._get_model()
        vector = model.encode([query], normalize_embeddings=True, convert_to_numpy=True)[0]
        return vector.tolist()

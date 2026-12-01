"""Document chunking using LangChain RecursiveCharacterTextSplitter."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List

from langchain_text_splitters import RecursiveCharacterTextSplitter

from config.settings import get_settings
from rag.document_loader import LoadedDocument


@dataclass(frozen=True)
class DocumentChunk:
    """A single indexed text chunk with provenance metadata."""

    chunk_id: str
    text: str
    source: str
    title: str
    chunk_index: int


class DocumentSplitter:
    """Splits AWS documents into overlapping semantic chunks."""

    def __init__(self, chunk_size: int | None = None, chunk_overlap: int | None = None) -> None:
        settings = get_settings()
        self.chunk_size = chunk_size or settings.chunk_size
        self.chunk_overlap = chunk_overlap or settings.chunk_overlap
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap,
            separators=["\n## ", "\n### ", "\n\n", "\n", ". ", " ", ""],
        )

    def split_documents(self, documents: List[LoadedDocument]) -> List[DocumentChunk]:
        """Split loaded documents into deterministic DocumentChunk instances."""
        chunks: List[DocumentChunk] = []
        for doc in documents:
            splits = self._splitter.split_text(doc.content)
            stem = Path(doc.source).stem
            for idx, chunk_text in enumerate(splits):
                clean_chunk = chunk_text.strip()
                if not clean_chunk:
                    continue
                chunks.append(
                    DocumentChunk(
                        chunk_id=f"{stem}::chunk_{idx}",
                        text=clean_chunk,
                        source=doc.source,
                        title=doc.title,
                        chunk_index=idx,
                    )
                )
        return chunks

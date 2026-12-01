"""Document loading and text extraction for AWS knowledge base files."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from config.settings import get_settings

SUPPORTED_EXTENSIONS = {".md", ".txt"}


@dataclass(frozen=True)
class LoadedDocument:
    """Represents a cleaned AWS documentation file loaded from disk."""

    content: str
    source: str
    title: str
    file_path: str


def _extract_title(text: str, fallback_name: str) -> str:
    """Extract first Markdown H1 heading or fall back to formatted filename."""
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return fallback_name.replace("_", " ").title()


def _clean_text(text: str) -> str:
    """Normalize line endings and collapse excessive blank lines."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    return normalized.strip()


class DocumentLoader:
    """Loads AWS documentation files from the configured knowledge base directory."""

    def __init__(self, docs_dir: Optional[Path] = None) -> None:
        settings = get_settings()
        self.docs_dir = Path(docs_dir or settings.knowledge_base_directory)

    def load_documents(self) -> List[LoadedDocument]:
        """Load and clean all supported documentation files sorted deterministically."""
        if not self.docs_dir.exists():
            return []

        documents: List[LoadedDocument] = []
        for path in sorted(self.docs_dir.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            raw_text = path.read_text(encoding="utf-8")
            cleaned = _clean_text(raw_text)
            if not cleaned:
                continue
            relative_source = path.relative_to(self.docs_dir).as_posix()
            title = _extract_title(cleaned, path.stem)
            documents.append(
                LoadedDocument(
                    content=cleaned,
                    source=relative_source,
                    title=title,
                    file_path=str(path),
                )
            )
        return documents

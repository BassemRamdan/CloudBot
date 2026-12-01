"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Tuple

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"
DEFAULT_ALLOWED_INSTANCE_TYPES: Tuple[str, ...] = (
    "t2.micro",
    "t2.small",
    "t3.micro",
    "t3.small",
)
MANDATORY_EC2_TAGS: Dict[str, str] = {
    "Project": "CloudBot",
    "ManagedBy": "CloudBot",
    "Environment": "Testing",
    "Owner": "Student",
}
MAX_EC2_INSTANCE_COUNT = 1


def _parse_csv_tuple(value: str | None, fallback: Tuple[str, ...]) -> Tuple[str, ...]:
    """Parse a comma-separated environment string into a normalized tuple."""
    if not value or not value.strip():
        return fallback
    items = tuple(part.strip() for part in value.split(",") if part.strip())
    return items or fallback


def _resolve_path(raw_path: str | None, default_path: Path) -> Path:
    """Resolve a path from env, anchoring relative paths to BASE_DIR."""
    if not raw_path or not raw_path.strip():
        return default_path
    candidate = Path(raw_path.strip())
    if candidate.is_absolute():
        return candidate
    return (BASE_DIR / candidate).resolve()


@dataclass(frozen=True)
class Settings:
    """Immutable runtime configuration for CloudBot."""

    base_dir: Path = BASE_DIR
    groq_api_key: str = ""
    groq_model: str = DEFAULT_GROQ_MODEL
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_session_token: str = ""
    aws_region: str = "us-east-1"
    ami_id: str = ""
    allowed_instance_types: Tuple[str, ...] = DEFAULT_ALLOWED_INSTANCE_TYPES
    max_instance_count: int = MAX_EC2_INSTANCE_COUNT
    mandatory_tags: Dict[str, str] = field(default_factory=lambda: dict(MANDATORY_EC2_TAGS))
    chroma_persist_directory: Path = BASE_DIR / "data" / "chroma_db"
    knowledge_base_directory: Path = BASE_DIR / "knowledge_base" / "aws_documentation"
    embedding_model_name: str = "all-MiniLM-L6-v2"
    log_directory: Path = BASE_DIR / "logs"
    activity_log_file: Path = BASE_DIR / "logs" / "activity.jsonl"
    chunk_size: int = 800
    chunk_overlap: int = 150
    rag_top_k: int = 4

    def has_groq_key(self) -> bool:
        """Return True when a non-empty Groq API key is configured."""
        return bool(self.groq_api_key.strip())

    def has_aws_credentials(self) -> bool:
        """Return True when AWS access key and secret key are configured."""
        return bool(self.aws_access_key_id.strip() and self.aws_secret_access_key.strip())

    def redacted_summary(self) -> Dict[str, str]:
        """Return a safe non-secret summary of active configuration."""
        return {
            "groq_model": self.groq_model,
            "groq_api_key_configured": str(self.has_groq_key()),
            "aws_region": self.aws_region,
            "ami_id": self.ami_id or "(not set)",
            "aws_credentials_configured": str(self.has_aws_credentials()),
            "aws_session_token_present": str(bool(self.aws_session_token.strip())),
            "allowed_instance_types": ", ".join(self.allowed_instance_types),
            "max_instance_count": str(self.max_instance_count),
            "embedding_model_name": self.embedding_model_name,
            "chroma_persist_directory": str(self.chroma_persist_directory),
        }


_cached_settings: Settings | None = None


def get_settings(reload: bool = False) -> Settings:
    """Load and cache application settings from environment and .env file."""
    global _cached_settings
    if _cached_settings is not None and not reload:
        return _cached_settings

    dotenv_path = BASE_DIR / ".env"
    if dotenv_path.exists():
        load_dotenv(dotenv_path=dotenv_path, override=False)

    log_dir = BASE_DIR / "logs"
    _cached_settings = Settings(
        base_dir=BASE_DIR,
        groq_api_key=os.getenv("GROQ_API_KEY", "").strip(),
        groq_model=os.getenv("GROQ_MODEL", "").strip() or DEFAULT_GROQ_MODEL,
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "").strip(),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "").strip(),
        aws_session_token=os.getenv("AWS_SESSION_TOKEN", "").strip(),
        aws_region=os.getenv("AWS_REGION", "").strip() or "us-east-1",
        ami_id=os.getenv("AMI_ID", "").strip(),
        allowed_instance_types=_parse_csv_tuple(
            os.getenv("ALLOWED_INSTANCE_TYPES"),
            DEFAULT_ALLOWED_INSTANCE_TYPES,
        ),
        max_instance_count=MAX_EC2_INSTANCE_COUNT,
        mandatory_tags=dict(MANDATORY_EC2_TAGS),
        chroma_persist_directory=_resolve_path(
            os.getenv("CHROMA_PERSIST_DIRECTORY"),
            BASE_DIR / "data" / "chroma_db",
        ),
        knowledge_base_directory=BASE_DIR / "knowledge_base" / "aws_documentation",
        embedding_model_name=os.getenv("EMBEDDING_MODEL", "").strip() or "all-MiniLM-L6-v2",
        log_directory=log_dir,
        activity_log_file=log_dir / "activity.jsonl",
    )
    return _cached_settings

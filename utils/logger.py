"""Structured application and activity logging for CloudBot."""

from __future__ import annotations

import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Dict, List, Optional

from config.settings import get_settings
from utils.helpers import utc_now_iso


def get_logger(name: str = "cloudbot") -> logging.Logger:
    """Return a configured logger writing to console and logs/cloudbot.log."""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    settings = get_settings()
    settings.log_directory.mkdir(parents=True, exist_ok=True)
    log_path = settings.log_directory / "cloudbot.log"

    logger.setLevel(logging.INFO)
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        log_path,
        maxBytes=1_048_576,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    logger.propagate = False
    return logger


class ActivityLogger:
    """Persists EC2 and security audit events as JSON lines for UI and auditing."""

    def __init__(self, log_file: Optional[Path] = None) -> None:
        settings = get_settings()
        self.log_file = log_file or settings.activity_log_file
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        self._logger = get_logger("cloudbot.activity")

    def log_event(
        self,
        operation_type: str,
        status: str,
        instance_id: str = "-",
        details: str = "",
        error: str = "",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Append a structured activity record to the JSONL audit file."""
        record: Dict[str, Any] = {
            "timestamp": utc_now_iso(),
            "operation_type": operation_type,
            "instance_id": instance_id or "-",
            "status": status,
            "details": details,
            "error": error,
        }
        if metadata:
            record["metadata"] = metadata

        with self.log_file.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

        log_msg = f"[{operation_type}] status={status} instance={record['instance_id']} {details}"
        if error:
            self._logger.warning("%s | error=%s", log_msg, error)
        else:
            self._logger.info(log_msg)

        return record

    def read_recent(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Read up to `limit` most recent activity log records (newest first)."""
        if not self.log_file.exists():
            return []

        records: List[Dict[str, Any]] = []
        with self.log_file.open("r", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    records.append(json.loads(stripped))
                except json.JSONDecodeError:
                    continue

        return list(reversed(records[-limit:]))

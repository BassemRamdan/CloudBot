"""Shared validation, formatting, and redaction helpers."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Dict, Iterable, List

_INSTANCE_ID_RE = re.compile(r"^i-[0-9a-f]{8,17}$")
_AMI_ID_RE = re.compile(r"^ami-[0-9a-f]{8,17}$")
_SECURITY_GROUP_ID_RE = re.compile(r"^sg-[0-9a-f]{8,17}$")
_VPC_ID_RE = re.compile(r"^vpc-[0-9a-f]{8,17}$")


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_valid_instance_id(instance_id: str) -> bool:
    """Validate AWS EC2 instance ID syntax (e.g., i-0123456789abcdef0)."""
    if not isinstance(instance_id, str):
        return False
    return bool(_INSTANCE_ID_RE.match(instance_id.strip()))


def is_valid_ami_id(ami_id: str) -> bool:
    """Validate AWS AMI ID syntax (e.g., ami-0123456789abcdef0)."""
    if not isinstance(ami_id, str):
        return False
    return bool(_AMI_ID_RE.match(ami_id.strip()))


def is_valid_security_group_id(group_id: str) -> bool:
    """Validate AWS Security Group ID syntax (e.g., sg-0123456789abcdef0)."""
    if not isinstance(group_id, str):
        return False
    return bool(_SECURITY_GROUP_ID_RE.match(group_id.strip()))


def is_valid_vpc_id(vpc_id: str) -> bool:
    """Validate AWS VPC ID syntax (e.g., vpc-0123456789abcdef0)."""
    if not isinstance(vpc_id, str):
        return False
    return bool(_VPC_ID_RE.match(vpc_id.strip()))


def mask_secret(value: str, visible_chars: int = 4) -> str:
    """Mask sensitive tokens or keys so only trailing characters remain visible."""
    if not value:
        return ""
    clean = value.strip()
    if len(clean) <= visible_chars:
        return "*" * len(clean)
    return "*" * (len(clean) - visible_chars) + clean[-visible_chars:]


def truncate_text(text: str, max_length: int = 300) -> str:
    """Safely truncate text for display or logs."""
    if len(text) <= max_length:
        return text
    return text[: max_length - 3].rstrip() + "..."


def normalize_tags(tags: Iterable[Dict[str, str]] | None) -> Dict[str, str]:
    """Convert AWS Tag list ([{'Key': ..., 'Value': ...}]) into a flat dict."""
    result: Dict[str, str] = {}
    if not tags:
        return result
    for entry in tags:
        key = entry.get("Key")
        if key is not None:
            result[str(key)] = str(entry.get("Value", ""))
    return result


def dict_to_aws_tags(tag_map: Dict[str, str]) -> List[Dict[str, str]]:
    """Convert a flat tag dictionary into the AWS Boto3 Tags structure."""
    return [{"Key": str(k), "Value": str(v)} for k, v in tag_map.items()]

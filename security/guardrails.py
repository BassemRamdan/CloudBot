"""Mandatory security guardrails enforced in Python for all EC2 operations."""

from __future__ import annotations

import ipaddress
import re
from typing import Any, Dict, Optional, Sequence, Tuple

from config.settings import MANDATORY_EC2_TAGS, MAX_EC2_INSTANCE_COUNT, get_settings
from utils.helpers import (
    is_valid_ami_id,
    is_valid_instance_id,
    is_valid_security_group_id,
    is_valid_vpc_id,
)

MAX_USER_DATA_BYTES = 16_384
MAX_SECURITY_GROUPS_PER_INSTANCE = 5
ALLOWED_PROTOCOLS = {"tcp", "udp", "icmp"}
RESTRICTED_PUBLIC_ADMIN_PORTS = {22, 3389}
LIFECYCLE_ACTIONS = {"start", "stop", "reboot"}

_SECRET_LEAK_RE = re.compile(
    r"(AKIA[0-9A-Z]{16}|ASIA[0-9A-Z]{16}|AWS_SECRET_ACCESS_KEY\s*=|AWS_SESSION_TOKEN\s*=)",
    flags=re.IGNORECASE,
)
_SG_NAME_RE = re.compile(r"^[a-zA-Z0-9 ._\-:/()#,@\[\]+=&;{}!$*]{1,255}$")
_KEY_NAME_RE = re.compile(r"^[a-zA-Z0-9._\-]{1,255}$")


class GuardrailViolation(Exception):
    """Raised when an operation violates CloudBot security policies."""

    def __init__(self, message: str, field: str = "policy") -> None:
        super().__init__(message)
        self.message = message
        self.field = field


def validate_instance_type(
    instance_type: str,
    allowed_types: Optional[Sequence[str]] = None,
) -> str:
    """Validate that the requested EC2 instance type is in the micro/small allowlist."""
    settings = get_settings()
    allowlist = tuple(t.strip().lower() for t in (allowed_types or settings.allowed_instance_types))
    normalized = (instance_type or "").strip().lower()

    if not normalized:
        raise GuardrailViolation(
            f"Instance type is required. Allowed types: {', '.join(allowlist)}.",
            field="instance_type",
        )

    if normalized not in allowlist:
        raise GuardrailViolation(
            f"Instance type '{instance_type}' is not permitted. "
            f"CloudBot only allows micro/small types: {', '.join(allowlist)}.",
            field="instance_type",
        )

    return normalized


def validate_instance_count(count: Any, max_count: int = MAX_EC2_INSTANCE_COUNT) -> int:
    """Enforce that exactly one EC2 instance may be created per request."""
    if count is None:
        return 1

    if isinstance(count, bool):
        raise GuardrailViolation(
            "Invalid instance count. Exactly 1 EC2 instance is allowed per creation request.",
            field="count",
        )

    try:
        numeric_count = int(count)
    except (TypeError, ValueError) as exc:
        raise GuardrailViolation(
            f"Invalid instance count '{count}'. Exactly 1 EC2 instance is allowed per request.",
            field="count",
        ) from exc

    if numeric_count != max_count or numeric_count < 1:
        raise GuardrailViolation(
            f"Requested instance count ({numeric_count}) violates CloudBot policy. "
            f"Exactly {max_count} EC2 instance is allowed per creation request.",
            field="count",
        )

    return max_count


def enforce_mandatory_tags(
    user_tags: Optional[Dict[str, str]] = None,
    mandatory_tags: Optional[Dict[str, str]] = None,
) -> Dict[str, str]:
    """Merge optional tags with non-overridable mandatory CloudBot tags."""
    merged: Dict[str, str] = {}
    if user_tags:
        for key, value in user_tags.items():
            clean_key = str(key).strip()
            if clean_key:
                merged[clean_key] = str(value).strip()

    required = mandatory_tags or MANDATORY_EC2_TAGS
    for key, value in required.items():
        merged[key] = value

    return merged


def validate_single_instance_termination(instance_id: Any) -> str:
    """Ensure termination targets exactly one valid EC2 instance ID, never bulk targets."""
    if not isinstance(instance_id, str):
        raise GuardrailViolation(
            "A single valid EC2 instance ID string (e.g., i-0123456789abcdef0) is required for termination.",
            field="instance_id",
        )

    clean_id = instance_id.strip()
    lowered = clean_id.lower()
    if not clean_id or lowered in {"all", "*", "any", "everything"} or "," in clean_id or " " in clean_id:
        raise GuardrailViolation(
            "Bulk or wildcard termination is strictly forbidden. Provide exactly one valid EC2 instance ID.",
            field="instance_id",
        )

    if not is_valid_instance_id(clean_id):
        raise GuardrailViolation(
            f"Invalid EC2 instance ID '{clean_id}'. Expected format like 'i-0123456789abcdef0'.",
            field="instance_id",
        )

    return clean_id


def validate_ami_id_format(ami_id: Optional[str]) -> str:
    """Validate that an AMI ID is present and syntactically valid."""
    clean_ami = (ami_id or "").strip()
    if not clean_ami:
        raise GuardrailViolation(
            "AMI_ID is not configured. Set a valid AMI_ID in .env for your AWS_REGION before launching an instance.",
            field="ami_id",
        )
    if not is_valid_ami_id(clean_ami):
        raise GuardrailViolation(
            f"Invalid AMI ID format '{clean_ami}'. Expected format like 'ami-0123456789abcdef0'.",
            field="ami_id",
        )
    return clean_ami


def validate_user_data(user_data: Optional[str]) -> Optional[str]:
    """Validate optional EC2 User Data bootstrap script size and secret hygiene."""
    if user_data is None:
        return None
    if not isinstance(user_data, str):
        raise GuardrailViolation("user_data must be a UTF-8 string.", field="user_data")

    normalized = user_data.replace("\r\n", "\n").strip()
    if not normalized:
        return None

    encoded_size = len(normalized.encode("utf-8"))
    if encoded_size > MAX_USER_DATA_BYTES:
        raise GuardrailViolation(
            f"user_data exceeds the AWS EC2 16 KB limit ({encoded_size} bytes > {MAX_USER_DATA_BYTES} bytes).",
            field="user_data",
        )

    if _SECRET_LEAK_RE.search(normalized):
        raise GuardrailViolation(
            "Hardcoded AWS credentials or tokens were detected in user_data. "
            "Never embed AWS keys or session tokens inside EC2 User Data scripts.",
            field="user_data",
        )

    return normalized


def validate_security_group_ids(
    security_group_ids: Optional[Sequence[str]],
) -> Tuple[str, ...]:
    """Validate optional list of EC2 Security Group IDs (sg-...)."""
    if not security_group_ids:
        return ()

    if isinstance(security_group_ids, str):
        raw_items = [part.strip() for part in security_group_ids.split(",") if part.strip()]
    else:
        raw_items = [str(part).strip() for part in security_group_ids if str(part).strip()]

    if len(raw_items) > MAX_SECURITY_GROUPS_PER_INSTANCE:
        raise GuardrailViolation(
            f"At most {MAX_SECURITY_GROUPS_PER_INSTANCE} security groups can be attached at launch.",
            field="security_group_ids",
        )

    validated = []
    for sg_id in raw_items:
        if not is_valid_security_group_id(sg_id):
            raise GuardrailViolation(
                f"Invalid Security Group ID '{sg_id}'. Expected format like 'sg-0123456789abcdef0'.",
                field="security_group_ids",
            )
        if sg_id not in validated:
            validated.append(sg_id)
    return tuple(validated)


def validate_key_name(key_name: Optional[str], required: bool = False) -> Optional[str]:
    """Validate an EC2 key pair name."""
    if key_name is None or not str(key_name).strip():
        if required:
            raise GuardrailViolation("A non-empty key_name is required.", field="key_name")
        return None

    clean_name = str(key_name).strip()
    if not _KEY_NAME_RE.match(clean_name):
        raise GuardrailViolation(
            f"Invalid key pair name '{clean_name}'. Use 1-255 alphanumeric, '.', '_', or '-' characters.",
            field="key_name",
        )
    return clean_name


def validate_security_group_name(group_name: str) -> str:
    """Validate an EC2 Security Group name per AWS naming rules."""
    clean_name = (group_name or "").strip()
    if not clean_name:
        raise GuardrailViolation("Security group name is required.", field="group_name")
    if clean_name.lower().startswith("sg-"):
        raise GuardrailViolation(
            "Security group name cannot start with 'sg-'.",
            field="group_name",
        )
    if not _SG_NAME_RE.match(clean_name):
        raise GuardrailViolation(
            f"Invalid security group name '{clean_name}'. Must be 1-255 valid AWS ASCII characters.",
            field="group_name",
        )
    return clean_name


def validate_security_group_description(description: str) -> str:
    """Validate an EC2 Security Group description."""
    clean_desc = (description or "").strip()
    if not clean_desc:
        raise GuardrailViolation("Security group description is required.", field="description")
    if len(clean_desc) > 255:
        raise GuardrailViolation(
            "Security group description must be at most 255 characters.",
            field="description",
        )
    return clean_desc


def validate_optional_vpc_id(vpc_id: Optional[str]) -> Optional[str]:
    """Validate an optional VPC ID."""
    if vpc_id is None or not str(vpc_id).strip():
        return None
    clean_vpc = str(vpc_id).strip()
    if not is_valid_vpc_id(clean_vpc):
        raise GuardrailViolation(
            f"Invalid VPC ID '{clean_vpc}'. Expected format like 'vpc-0123456789abcdef0'.",
            field="vpc_id",
        )
    return clean_vpc


def validate_ingress_rule(
    protocol: str,
    from_port: Any,
    to_port: Any = None,
    cidr_ip: str = "0.0.0.0/0",
    description: str = "",
) -> Dict[str, Any]:
    """Validate an inbound security group rule and block public SSH/RDP (0.0.0.0/0)."""
    clean_proto = (protocol or "").strip().lower()
    if clean_proto not in ALLOWED_PROTOCOLS:
        raise GuardrailViolation(
            f"Protocol '{protocol}' is not permitted. Allowed protocols: {', '.join(sorted(ALLOWED_PROTOCOLS))}.",
            field="protocol",
        )

    try:
        start_port = int(from_port)
        end_port = int(from_port if to_port is None else to_port)
    except (TypeError, ValueError) as exc:
        raise GuardrailViolation("Port values must be integers.", field="from_port") from exc

    if clean_proto == "icmp":
        if start_port < -1 or end_port < -1 or start_port > 255 or end_port > 255:
            raise GuardrailViolation("ICMP type/code must be between -1 and 255.", field="from_port")
    else:
        if not (1 <= start_port <= 65535 and 1 <= end_port <= 65535) or start_port > end_port:
            raise GuardrailViolation(
                f"Invalid TCP/UDP port range ({start_port}-{end_port}). Ports must be 1..65535 with from_port <= to_port.",
                field="from_port",
            )

    raw_cidr = (cidr_ip or "").strip()
    if not raw_cidr:
        raise GuardrailViolation("An IPv4 CIDR block (e.g., 203.0.113.10/32 or 0.0.0.0/0) is required.", field="cidr_ip")
    try:
        network = ipaddress.IPv4Network(raw_cidr, strict=False)
    except ValueError as exc:
        raise GuardrailViolation(
            f"Invalid IPv4 CIDR '{raw_cidr}'. Expected format like '203.0.113.10/32' or '0.0.0.0/0'.",
            field="cidr_ip",
        ) from exc

    normalized_cidr = network.with_prefixlen
    if normalized_cidr == "0.0.0.0/0" and clean_proto in {"tcp", "udp"}:
        for admin_port in RESTRICTED_PUBLIC_ADMIN_PORTS:
            if start_port <= admin_port <= end_port:
                raise GuardrailViolation(
                    f"Opening administrative port {admin_port} to 0.0.0.0/0 is blocked by CloudBot security policy. "
                    "Restrict CIDR access to your specific IP (e.g., x.x.x.x/32).",
                    field="cidr_ip",
                )

    clean_desc = (description or "").strip()[:255]
    return {
        "protocol": clean_proto,
        "from_port": start_port,
        "to_port": end_port,
        "cidr_ip": normalized_cidr,
        "description": clean_desc,
    }


def validate_instance_lifecycle_action(instance_id: Any, action: str) -> Tuple[str, str]:
    """Validate single-instance ID and lifecycle action ('start', 'stop', 'reboot')."""
    clean_id = validate_single_instance_termination(instance_id)
    clean_action = (action or "").strip().lower()
    if clean_action not in LIFECYCLE_ACTIONS:
        raise GuardrailViolation(
            f"Unsupported lifecycle action '{action}'. Allowed actions: {', '.join(sorted(LIFECYCLE_ACTIONS))}.",
            field="action",
        )
    return clean_id, clean_action

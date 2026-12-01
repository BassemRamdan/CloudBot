"""Policy validation layer normalizing and checking EC2 write requests."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from config.settings import Settings, get_settings
from security.guardrails import (
    enforce_mandatory_tags,
    validate_ami_id_format,
    validate_ingress_rule,
    validate_instance_count,
    validate_instance_lifecycle_action,
    validate_instance_type,
    validate_key_name,
    validate_optional_vpc_id,
    validate_security_group_description,
    validate_security_group_ids,
    validate_security_group_name,
    validate_single_instance_termination,
    validate_user_data,
)
from utils.helpers import is_valid_security_group_id


@dataclass(frozen=True)
class ValidatedCreateRequest:
    """Validated and normalized EC2 creation parameters."""

    instance_type: str
    ami_id: str
    count: int
    region: str
    instance_name: str
    tags: Dict[str, str]
    user_data: Optional[str] = None
    security_group_ids: Tuple[str, ...] = ()
    key_name: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize validated parameters canonically for confirmation hashing."""
        return {
            "instance_type": self.instance_type,
            "ami_id": self.ami_id,
            "count": self.count,
            "region": self.region,
            "instance_name": self.instance_name,
            "tags": dict(sorted(self.tags.items())),
            "user_data": self.user_data or "",
            "security_group_ids": list(self.security_group_ids),
            "key_name": self.key_name or "",
        }


@dataclass(frozen=True)
class ValidatedTerminateRequest:
    """Validated EC2 termination parameters."""

    instance_id: str

    def to_dict(self) -> Dict[str, Any]:
        """Serialize validated parameters canonically for confirmation hashing."""
        return {"instance_id": self.instance_id}


@dataclass(frozen=True)
class ValidatedLifecycleRequest:
    """Validated EC2 start/stop/reboot parameters."""

    instance_id: str
    action: str

    def to_dict(self) -> Dict[str, Any]:
        """Serialize validated parameters canonically for confirmation hashing."""
        return {"instance_id": self.instance_id, "action": self.action}


@dataclass(frozen=True)
class ValidatedSecurityGroupCreateRequest:
    """Validated Security Group creation parameters."""

    group_name: str
    description: str
    vpc_id: Optional[str]
    region: str
    tags: Dict[str, str]
    ingress_rules: Tuple[Dict[str, Any], ...] = field(default_factory=tuple)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize validated parameters canonically for confirmation hashing."""
        return {
            "group_name": self.group_name,
            "description": self.description,
            "vpc_id": self.vpc_id or "",
            "region": self.region,
            "tags": dict(sorted(self.tags.items())),
            "ingress_rules": list(self.ingress_rules),
        }


@dataclass(frozen=True)
class ValidatedSecurityGroupRuleRequest:
    """Validated Security Group inbound rule parameters."""

    group_id: str
    protocol: str
    from_port: int
    to_port: int
    cidr_ip: str
    description: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Serialize validated parameters canonically for confirmation hashing."""
        return {
            "group_id": self.group_id,
            "protocol": self.protocol,
            "from_port": self.from_port,
            "to_port": self.to_port,
            "cidr_ip": self.cidr_ip,
            "description": self.description,
        }


@dataclass(frozen=True)
class ValidatedKeyPairRequest:
    """Validated EC2 Key Pair creation parameters."""

    key_name: str
    tags: Dict[str, str]

    def to_dict(self) -> Dict[str, Any]:
        """Serialize validated parameters canonically for confirmation hashing."""
        return {
            "key_name": self.key_name,
            "tags": dict(sorted(self.tags.items())),
        }


class PolicyValidator:
    """Validates all EC2 creation, lifecycle, security group, and key pair parameters."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    def validate_create_request(
        self,
        instance_type: str = "t3.micro",
        ami_id: Optional[str] = None,
        instance_name: Optional[str] = None,
        count: Any = 1,
        extra_tags: Optional[Dict[str, str]] = None,
        user_data: Optional[str] = None,
        security_group_ids: Optional[Sequence[str]] = None,
        key_name: Optional[str] = None,
    ) -> ValidatedCreateRequest:
        """Validate instance type, count, AMI format, user_data, SGs, key pair, and tags."""
        valid_type = validate_instance_type(
            instance_type=instance_type,
            allowed_types=self.settings.allowed_instance_types,
        )
        valid_count = validate_instance_count(
            count=count,
            max_count=self.settings.max_instance_count,
        )
        resolved_ami = validate_ami_id_format(ami_id if ami_id is not None else self.settings.ami_id)
        valid_user_data = validate_user_data(user_data)
        valid_sgs = validate_security_group_ids(security_group_ids)
        valid_key = validate_key_name(key_name, required=False)

        clean_name = (instance_name or "").strip() or "CloudBot-Instance"
        merged_user_tags = dict(extra_tags or {})
        merged_user_tags.setdefault("Name", clean_name)

        enforced_tags = enforce_mandatory_tags(
            user_tags=merged_user_tags,
            mandatory_tags=self.settings.mandatory_tags,
        )

        return ValidatedCreateRequest(
            instance_type=valid_type,
            ami_id=resolved_ami,
            count=valid_count,
            region=self.settings.aws_region,
            instance_name=clean_name,
            tags=enforced_tags,
            user_data=valid_user_data,
            security_group_ids=valid_sgs,
            key_name=valid_key,
        )

    def validate_terminate_request(self, instance_id: Any) -> ValidatedTerminateRequest:
        """Validate single-instance termination request."""
        valid_id = validate_single_instance_termination(instance_id)
        return ValidatedTerminateRequest(instance_id=valid_id)

    def validate_lifecycle_request(self, instance_id: Any, action: str) -> ValidatedLifecycleRequest:
        """Validate single-instance start/stop/reboot request."""
        valid_id, valid_action = validate_instance_lifecycle_action(instance_id, action)
        return ValidatedLifecycleRequest(instance_id=valid_id, action=valid_action)

    def validate_create_security_group_request(
        self,
        group_name: str,
        description: str,
        vpc_id: Optional[str] = None,
        ingress_rules: Optional[List[Dict[str, Any]]] = None,
    ) -> ValidatedSecurityGroupCreateRequest:
        """Validate Security Group creation and optional initial inbound rules."""
        valid_name = validate_security_group_name(group_name)
        valid_desc = validate_security_group_description(description)
        valid_vpc = validate_optional_vpc_id(vpc_id)

        validated_rules: List[Dict[str, Any]] = []
        for rule in ingress_rules or []:
            validated_rules.append(
                validate_ingress_rule(
                    protocol=rule.get("protocol", "tcp"),
                    from_port=rule.get("from_port"),
                    to_port=rule.get("to_port"),
                    cidr_ip=rule.get("cidr_ip", "0.0.0.0/0"),
                    description=rule.get("description", ""),
                )
            )

        enforced_tags = enforce_mandatory_tags(
            user_tags={"Name": valid_name},
            mandatory_tags=self.settings.mandatory_tags,
        )

        return ValidatedSecurityGroupCreateRequest(
            group_name=valid_name,
            description=valid_desc,
            vpc_id=valid_vpc,
            region=self.settings.aws_region,
            tags=enforced_tags,
            ingress_rules=tuple(validated_rules),
        )

    def validate_add_security_group_rule_request(
        self,
        group_id: str,
        protocol: str = "tcp",
        from_port: Any = 80,
        to_port: Any = None,
        cidr_ip: str = "0.0.0.0/0",
        description: str = "",
    ) -> ValidatedSecurityGroupRuleRequest:
        """Validate adding an inbound rule to an existing Security Group."""
        clean_sg = (group_id or "").strip()
        if not is_valid_security_group_id(clean_sg):
            from security.guardrails import GuardrailViolation

            raise GuardrailViolation(
                f"Invalid Security Group ID '{group_id}'. Expected format like 'sg-0123456789abcdef0'.",
                field="group_id",
            )
        rule = validate_ingress_rule(
            protocol=protocol,
            from_port=from_port,
            to_port=to_port,
            cidr_ip=cidr_ip,
            description=description,
        )
        return ValidatedSecurityGroupRuleRequest(
            group_id=clean_sg,
            protocol=rule["protocol"],
            from_port=rule["from_port"],
            to_port=rule["to_port"],
            cidr_ip=rule["cidr_ip"],
            description=rule["description"],
        )

    def validate_create_key_pair_request(self, key_name: str) -> ValidatedKeyPairRequest:
        """Validate creating an EC2 SSH key pair."""
        valid_name = validate_key_name(key_name, required=True)
        assert valid_name is not None
        enforced_tags = enforce_mandatory_tags(
            user_tags={"Name": valid_name},
            mandatory_tags=self.settings.mandatory_tags,
        )
        return ValidatedKeyPairRequest(key_name=valid_name, tags=enforced_tags)

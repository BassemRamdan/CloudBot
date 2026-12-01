"""Unit tests for CloudBot mandatory security guardrails and policy validator."""

import pytest

from config.settings import MANDATORY_EC2_TAGS, Settings
from security.guardrails import (
    MAX_USER_DATA_BYTES,
    GuardrailViolation,
    enforce_mandatory_tags,
    validate_ami_id_format,
    validate_ingress_rule,
    validate_instance_count,
    validate_instance_lifecycle_action,
    validate_instance_type,
    validate_security_group_ids,
    validate_security_group_name,
    validate_single_instance_termination,
    validate_user_data,
)
from security.policy_validator import PolicyValidator


@pytest.mark.parametrize("instance_type", ["t2.micro", "t2.small", "t3.micro", "t3.small", " T3.Micro "])
def test_allowed_instance_types(instance_type: str) -> None:
    assert validate_instance_type(instance_type) == instance_type.strip().lower()


@pytest.mark.parametrize("instance_type", ["t3.medium", "t3.large", "m5.large", "c5.xlarge", "g4dn.xlarge", ""])
def test_rejected_instance_types(instance_type: str) -> None:
    with pytest.raises(GuardrailViolation) as exc_info:
        validate_instance_type(instance_type)
    assert exc_info.value.field == "instance_type"


def test_instance_count_enforces_exactly_one() -> None:
    assert validate_instance_count(1) == 1
    assert validate_instance_count(None) == 1

    for bad_count in (0, -1, 2, 5, 10, True, "2", "abc"):
        with pytest.raises(GuardrailViolation) as exc_info:
            validate_instance_count(bad_count)
        assert exc_info.value.field == "count"


def test_mandatory_tags_present_and_non_overridable() -> None:
    # Even if an LLM/user tries to override mandatory tags, CloudBot enforces canonical values.
    tags = enforce_mandatory_tags(
        user_tags={
            "Name": "flask-server",
            "Project": "EvilOverride",
            "Owner": "Anonymous",
        }
    )
    assert tags["Name"] == "flask-server"
    for key, expected_val in MANDATORY_EC2_TAGS.items():
        assert tags[key] == expected_val


def test_termination_rejects_bulk_and_invalid_ids() -> None:
    assert validate_single_instance_termination("i-0123456789abcdef0") == "i-0123456789abcdef0"

    for bad_target in ("all", "*", "any", "i-123,i-456", "i-invalid", "", "my-server"):
        with pytest.raises(GuardrailViolation) as exc_info:
            validate_single_instance_termination(bad_target)
        assert exc_info.value.field == "instance_id"


def test_policy_validator_create_request_applies_all_guardrails() -> None:
    settings = Settings(ami_id="ami-0123456789abcdef0", aws_region="us-east-1")
    validator = PolicyValidator(settings=settings)

    validated = validator.validate_create_request(
        instance_type="t3.small",
        instance_name="web-test",
        count=1,
    )
    assert validated.instance_type == "t3.small"
    assert validated.count == 1
    assert validated.ami_id == "ami-0123456789abcdef0"
    assert validated.tags["Name"] == "web-test"
    for key, val in MANDATORY_EC2_TAGS.items():
        assert validated.tags[key] == val


def test_validate_ami_id_format_rejects_empty_or_malformed() -> None:
    assert validate_ami_id_format("ami-0abc1234") == "ami-0abc1234"
    with pytest.raises(GuardrailViolation):
        validate_ami_id_format("")
    with pytest.raises(GuardrailViolation):
        validate_ami_id_format("not-an-ami")


def test_user_data_validation_enforces_size_and_secret_hygiene() -> None:
    script = "#!/bin/bash\nyum install -y nginx\n"
    assert validate_user_data(script) == script.strip()
    assert validate_user_data("   ") is None

    with pytest.raises(GuardrailViolation) as exc_size:
        validate_user_data("a" * (MAX_USER_DATA_BYTES + 1))
    assert exc_size.value.field == "user_data"

    with pytest.raises(GuardrailViolation) as exc_secret:
        validate_user_data("export AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE")
    assert exc_secret.value.field == "user_data"


def test_security_group_ids_and_ingress_rule_guardrails() -> None:
    assert validate_security_group_ids(["sg-0123456789abcdef0"]) == ("sg-0123456789abcdef0",)
    with pytest.raises(GuardrailViolation):
        validate_security_group_ids(["not-a-sg"])

    assert validate_security_group_name("flask-web-sg") == "flask-web-sg"
    with pytest.raises(GuardrailViolation):
        validate_security_group_name("sg-cannot-start-with-sg")

    # Public HTTP allowed
    http_rule = validate_ingress_rule("tcp", 80, 80, "0.0.0.0/0", "HTTP")
    assert http_rule["from_port"] == 80 and http_rule["cidr_ip"] == "0.0.0.0/0"

    # Public 0.0.0.0/0 on SSH (22) and RDP (3389) blocked
    for port in (22, 3389):
        with pytest.raises(GuardrailViolation) as exc_adm:
            validate_ingress_rule("tcp", port, port, "0.0.0.0/0")
        assert exc_adm.value.field == "cidr_ip"

    # Specific /32 SSH IP allowed
    ssh_rule = validate_ingress_rule("tcp", 22, 22, "203.0.113.10/32", "Admin SSH")
    assert ssh_rule["cidr_ip"] == "203.0.113.10/32"


def test_lifecycle_action_validation() -> None:
    assert validate_instance_lifecycle_action("i-0123456789abcdef0", "STOP") == (
        "i-0123456789abcdef0",
        "stop",
    )
    with pytest.raises(GuardrailViolation):
        validate_instance_lifecycle_action("all", "stop")
    with pytest.raises(GuardrailViolation):
        validate_instance_lifecycle_action("i-0123456789abcdef0", "destroy")

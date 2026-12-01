"""Unit tests for mocked AWS EC2 integration and error handling (no real AWS calls)."""

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError

from aws.aws_client import AWSClientFactory
from aws.aws_exceptions import (
    AWSServiceUnavailableError,
    ExpiredCredentialsError,
    InsufficientPermissionsError,
    InvalidResourceError,
    MissingCredentialsError,
)
from aws.ec2_manager import EC2Manager
from config.settings import MANDATORY_EC2_TAGS, Settings
from security.confirmation import ConfirmationError, ConfirmationManager
from security.guardrails import GuardrailViolation
from security.policy_validator import PolicyValidator
from utils.logger import ActivityLogger


def _make_client_error(code: str, message: str, operation: str = "DescribeInstances") -> ClientError:
    return ClientError(
        error_response={"Error": {"Code": code, "Message": message}},
        operation_name=operation,
    )


def _sample_raw_instance(instance_id: str = "i-0123456789abcdef0", state: str = "running") -> dict:
    return {
        "InstanceId": instance_id,
        "InstanceType": "t3.micro",
        "ImageId": "ami-0123456789abcdef0",
        "State": {"Name": state},
        "PublicIpAddress": "54.12.34.56",
        "PrivateIpAddress": "10.0.1.25",
        "Placement": {"AvailabilityZone": "us-east-1a"},
        "VpcId": "vpc-11112222",
        "SubnetId": "subnet-33334444",
        "LaunchTime": datetime(2026, 11, 1, 12, 0, tzinfo=timezone.utc),
        "SecurityGroups": [{"GroupId": "sg-12345", "GroupName": "default"}],
        "Tags": [
            {"Key": "Name", "Value": "testing-server"},
            {"Key": "Project", "Value": "CloudBot"},
        ],
    }


def _make_manager(tmp_path: Path, mock_ec2: MagicMock) -> EC2Manager:
    settings = Settings(
        aws_access_key_id="AKIA_FAKE",
        aws_secret_access_key="SECRET_FAKE",
        aws_session_token="TOKEN_FAKE",
        aws_region="us-east-1",
        ami_id="ami-0123456789abcdef0",
        log_directory=tmp_path,
        activity_log_file=tmp_path / "activity.jsonl",
    )
    logger = ActivityLogger(log_file=tmp_path / "activity.jsonl")
    return EC2Manager(
        settings=settings,
        activity_logger=logger,
        policy_validator=PolicyValidator(settings),
        ec2_client=mock_ec2,
    )


def test_list_and_get_instance_details_with_mocked_ec2(tmp_path: Path) -> None:
    mock_ec2 = MagicMock()
    paginator = MagicMock()
    paginator.paginate.return_value = [
        {"Reservations": [{"Instances": [_sample_raw_instance()]}]}
    ]
    mock_ec2.get_paginator.return_value = paginator
    mock_ec2.describe_instances.return_value = {
        "Reservations": [{"Instances": [_sample_raw_instance()]}]
    }

    manager = _make_manager(tmp_path, mock_ec2)
    listed = manager.list_instances(state_filter="running")
    assert len(listed) == 1
    assert listed[0]["instance_id"] == "i-0123456789abcdef0"
    assert listed[0]["name"] == "testing-server"

    details = manager.get_instance_details("i-0123456789abcdef0")
    assert details["instance_type"] == "t3.micro"
    assert details["public_ip"] == "54.12.34.56"


def test_invalid_instance_id_rejected(tmp_path: Path) -> None:
    mock_ec2 = MagicMock()
    manager = _make_manager(tmp_path, mock_ec2)

    with pytest.raises(InvalidResourceError):
        manager.get_instance_details("not-a-valid-id")
    mock_ec2.describe_instances.assert_not_called()


def test_create_instance_requires_confirmation_and_enforces_tags(tmp_path: Path) -> None:
    mock_ec2 = MagicMock()
    mock_ec2.describe_images.return_value = {
        "Images": [{"ImageId": "ami-0123456789abcdef0", "State": "available", "Name": "al2023"}]
    }
    mock_ec2.run_instances.return_value = {
        "Instances": [_sample_raw_instance("i-0abcdef1234567890", state="pending")]
    }

    manager = _make_manager(tmp_path, mock_ec2)
    cm = ConfirmationManager()

    # Without confirmation -> blocked before any Boto3 write call
    with pytest.raises(ConfirmationError):
        manager.create_instance(cm, instance_type="t3.micro", instance_name="flask-app")
    mock_ec2.run_instances.assert_not_called()

    # Stage and explicitly confirm
    validated = manager.policy_validator.validate_create_request(
        instance_type="t3.micro",
        instance_name="flask-app",
        count=1,
    )
    action = cm.stage_action("create_ec2_instance", validated.to_dict(), "Launch flask-app")
    cm.confirm(action.action_id)

    created = manager.create_instance(
        cm,
        instance_type="t3.micro",
        instance_name="flask-app",
        count=1,
        action_id=action.action_id,
    )
    assert created["instance_id"] == "i-0abcdef1234567890"
    call_kwargs = mock_ec2.run_instances.call_args.kwargs
    assert call_kwargs["MinCount"] == 1
    assert call_kwargs["MaxCount"] == 1
    sent_tags = {t["Key"]: t["Value"] for t in call_kwargs["TagSpecifications"][0]["Tags"]}
    for key, val in MANDATORY_EC2_TAGS.items():
        assert sent_tags[key] == val


def test_terminate_instance_blocks_unauthorized_and_unconfirmed(tmp_path: Path) -> None:
    mock_ec2 = MagicMock()
    mock_ec2.describe_instances.return_value = {
        "Reservations": [{"Instances": [_sample_raw_instance("i-0123456789abcdef0", state="running")]}]
    }
    mock_ec2.terminate_instances.side_effect = _make_client_error(
        "UnauthorizedOperation",
        "You are not authorized to perform this operation.",
        operation="TerminateInstances",
    )

    manager = _make_manager(tmp_path, mock_ec2)
    cm = ConfirmationManager()

    # Bulk termination attempt blocked by guardrail
    with pytest.raises(GuardrailViolation):
        manager.terminate_instance(cm, "all")

    # Unconfirmed single-ID termination blocked
    with pytest.raises(ConfirmationError):
        manager.terminate_instance(cm, "i-0123456789abcdef0")
    mock_ec2.terminate_instances.assert_not_called()

    # Confirmed termination surfaces InsufficientPermissionsError cleanly
    validated = manager.policy_validator.validate_terminate_request("i-0123456789abcdef0")
    action = cm.stage_action("terminate_ec2_instance", validated.to_dict(), "Terminate server")
    cm.confirm(action.action_id)

    with pytest.raises(InsufficientPermissionsError):
        manager.terminate_instance(cm, "i-0123456789abcdef0", action_id=action.action_id)


def test_aws_connection_failures_handled_cleanly() -> None:
    # Missing credentials
    factory_missing = AWSClientFactory(Settings(aws_access_key_id="", aws_secret_access_key=""))
    result_missing = factory_missing.test_connection()
    assert result_missing["connected"] is False
    assert result_missing["error_code"] == "MissingCredentials"

    # Expired temporary AWS Academy token
    factory_expired = AWSClientFactory(
        Settings(aws_access_key_id="AKIA", aws_secret_access_key="SECRET", aws_session_token="OLD")
    )
    sts_mock = MagicMock()
    sts_mock.get_caller_identity.side_effect = _make_client_error(
        "ExpiredToken", "The security token included in the request is expired", operation="GetCallerIdentity"
    )
    factory_expired.get_sts_client = MagicMock(return_value=sts_mock)
    result_expired = factory_expired.test_connection()
    assert result_expired["connected"] is False
    assert result_expired["error_code"] == "ExpiredToken"

    # Endpoint unreachable
    factory_net = AWSClientFactory(Settings(aws_access_key_id="AKIA", aws_secret_access_key="SECRET"))
    sts_net = MagicMock()
    sts_net.get_caller_identity.side_effect = EndpointConnectionError(endpoint_url="https://sts.us-east-1.amazonaws.com")
    factory_net.get_sts_client = MagicMock(return_value=sts_net)
    result_net = factory_net.test_connection()
    assert result_net["connected"] is False
    assert result_net["error_code"] == "ServiceUnavailable"


def test_create_instance_with_user_data_security_group_and_key(tmp_path: Path) -> None:
    mock_ec2 = MagicMock()
    mock_ec2.describe_images.return_value = {
        "Images": [{"ImageId": "ami-0123456789abcdef0", "State": "available", "Name": "al2023"}]
    }
    mock_ec2.describe_security_groups.return_value = {
        "SecurityGroups": [{"GroupId": "sg-0123456789abcdef0", "GroupName": "flask-sg"}]
    }
    mock_ec2.run_instances.return_value = {
        "Instances": [_sample_raw_instance("i-09998887776665554", state="pending")]
    }

    manager = _make_manager(tmp_path, mock_ec2)
    cm = ConfirmationManager()
    user_data = "#!/bin/bash\npip3 install flask"
    validated = manager.policy_validator.validate_create_request(
        instance_type="t3.micro",
        instance_name="flask-app",
        user_data=user_data,
        security_group_ids=["sg-0123456789abcdef0"],
        key_name="lab-key",
    )
    action = cm.stage_action("create_ec2_instance", validated.to_dict(), "Launch flask-app")
    cm.confirm(action.action_id)

    created = manager.create_instance(
        cm,
        instance_type="t3.micro",
        instance_name="flask-app",
        user_data=user_data,
        security_group_ids=["sg-0123456789abcdef0"],
        key_name="lab-key",
        action_id=action.action_id,
    )
    assert created["instance_id"] == "i-09998887776665554"
    kwargs = mock_ec2.run_instances.call_args.kwargs
    assert kwargs["UserData"] == user_data
    assert kwargs["SecurityGroupIds"] == ["sg-0123456789abcdef0"]
    assert kwargs["KeyName"] == "lab-key"


def test_create_security_group_and_add_rule_with_confirmation(tmp_path: Path) -> None:
    mock_ec2 = MagicMock()
    mock_ec2.create_security_group.return_value = {"GroupId": "sg-0123456789abcdef0"}
    mock_ec2.describe_security_groups.return_value = {
        "SecurityGroups": [
            {
                "GroupId": "sg-0123456789abcdef0",
                "GroupName": "flask-sg",
                "Description": "Flask web app SG",
                "VpcId": "vpc-1111",
                "IpPermissions": [],
                "IpPermissionsEgress": [],
            }
        ]
    }

    manager = _make_manager(tmp_path, mock_ec2)
    cm = ConfirmationManager()
    rules = [{"protocol": "tcp", "from_port": 5000, "to_port": 5000, "cidr_ip": "0.0.0.0/0"}]

    # Unconfirmed SG creation blocked
    with pytest.raises(ConfirmationError):
        manager.create_security_group(cm, "flask-sg", "Flask web app SG", ingress_rules=rules)
    mock_ec2.create_security_group.assert_not_called()

    validated_sg = manager.policy_validator.validate_create_security_group_request(
        group_name="flask-sg",
        description="Flask web app SG",
        ingress_rules=rules,
    )
    action_sg = cm.stage_action("create_security_group", validated_sg.to_dict(), "Create SG")
    cm.confirm(action_sg.action_id)

    sg = manager.create_security_group(
        cm,
        group_name="flask-sg",
        description="Flask web app SG",
        ingress_rules=rules,
        action_id=action_sg.action_id,
    )
    assert sg["group_id"] == "sg-0123456789abcdef0"
    mock_ec2.authorize_security_group_ingress.assert_called_once()

    # Add rule to existing SG after confirmation
    validated_rule = manager.policy_validator.validate_add_security_group_rule_request(
        group_id="sg-0123456789abcdef0",
        protocol="tcp",
        from_port=443,
        cidr_ip="0.0.0.0/0",
    )
    action_rule = cm.stage_action("add_security_group_rule", validated_rule.to_dict(), "Add HTTPS")
    cm.confirm(action_rule.action_id)

    rule_res = manager.add_security_group_rule(
        cm,
        group_id="sg-0123456789abcdef0",
        protocol="tcp",
        from_port=443,
        cidr_ip="0.0.0.0/0",
        action_id=action_rule.action_id,
    )
    assert rule_res["from_port"] == 443


def test_manage_instance_state_and_create_key_pair(tmp_path: Path) -> None:
    mock_ec2 = MagicMock()
    mock_ec2.describe_instances.return_value = {
        "Reservations": [{"Instances": [_sample_raw_instance("i-0123456789abcdef0", state="running")]}]
    }
    mock_ec2.stop_instances.return_value = {
        "StoppingInstances": [
            {
                "InstanceId": "i-0123456789abcdef0",
                "PreviousState": {"Name": "running"},
                "CurrentState": {"Name": "stopping"},
            }
        ]
    }
    mock_ec2.create_key_pair.return_value = {
        "KeyPairId": "key-0123456789abcdef0",
        "KeyName": "cloudbot-key",
        "KeyFingerprint": "aa:bb:cc",
        "KeyMaterial": "-----BEGIN RSA PRIVATE KEY-----\nSECRET_PEM\n-----END RSA PRIVATE KEY-----",
    }

    manager = _make_manager(tmp_path, mock_ec2)
    cm = ConfirmationManager()

    # Stop running instance
    val_stop = manager.policy_validator.validate_lifecycle_request("i-0123456789abcdef0", "stop")
    act_stop = cm.stage_action("manage_ec2_state", val_stop.to_dict(), "Stop instance")
    cm.confirm(act_stop.action_id)
    res_stop = manager.manage_instance_state(cm, "i-0123456789abcdef0", "stop", action_id=act_stop.action_id)
    assert res_stop["current_state"] == "stopping"

    # Create key pair and verify private PEM is NEVER written to activity log
    val_kp = manager.policy_validator.validate_create_key_pair_request("cloudbot-key")
    act_kp = cm.stage_action("create_key_pair", val_kp.to_dict(), "Create key pair")
    cm.confirm(act_kp.action_id)
    kp = manager.create_key_pair(cm, "cloudbot-key", action_id=act_kp.action_id)
    assert kp["key_name"] == "cloudbot-key"
    assert "SECRET_PEM" in kp["key_material"]

    log_contents = (tmp_path / "activity.jsonl").read_text(encoding="utf-8")
    assert "SECRET_PEM" not in log_contents

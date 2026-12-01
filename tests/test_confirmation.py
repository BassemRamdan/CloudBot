"""Unit tests for CloudBot human-in-the-loop confirmation state machine."""

import pytest

from security.confirmation import ConfirmationError, ConfirmationManager


def test_missing_confirmation_blocks_execution() -> None:
    cm = ConfirmationManager()
    params = {"instance_type": "t3.micro", "ami_id": "ami-0123456789abcdef0", "count": 1}

    with pytest.raises(ConfirmationError):
        cm.require_confirmed_action("create_ec2_instance", params)

    action = cm.stage_action("create_ec2_instance", params, summary="Launch 1x t3.micro")
    assert action.status == "pending"

    # Still pending (not confirmed by user yet) -> must block
    with pytest.raises(ConfirmationError):
        cm.require_confirmed_action("create_ec2_instance", params, action_id=action.action_id)


def test_explicit_confirmation_allows_exact_matching_action() -> None:
    cm = ConfirmationManager()
    params = {"instance_id": "i-0123456789abcdef0"}
    action = cm.stage_action("terminate_ec2_instance", params, summary="Terminate testing server")

    confirmed = cm.confirm(action.action_id)
    assert confirmed.status == "confirmed"

    verified = cm.require_confirmed_action("terminate_ec2_instance", params, action_id=action.action_id)
    assert verified.action_id == action.action_id

    cm.mark_executed(action.action_id)
    assert cm.active_action is None


def test_parameter_change_invalidates_confirmation() -> None:
    cm = ConfirmationManager()
    original_params = {"instance_type": "t3.micro", "ami_id": "ami-0123456789abcdef0", "count": 1}
    action = cm.stage_action("create_ec2_instance", original_params, summary="Launch t3.micro")
    cm.confirm(action.action_id)

    # Attempt execution with modified parameter -> invalidates confirmation
    mutated_params = {"instance_type": "t3.small", "ami_id": "ami-0123456789abcdef0", "count": 1}
    with pytest.raises(ConfirmationError) as exc_info:
        cm.require_confirmed_action("create_ec2_instance", mutated_params, action_id=action.action_id)

    assert "invalidated" in exc_info.value.message.lower()
    assert action.status == "invalidated"

    # Even original params can no longer run once invalidated
    with pytest.raises(ConfirmationError):
        cm.require_confirmed_action("create_ec2_instance", original_params, action_id=action.action_id)


def test_cancel_clears_pending_action() -> None:
    cm = ConfirmationManager()
    action = cm.stage_action("terminate_ec2_instance", {"instance_id": "i-0123456789abcdef0"}, "Terminate")
    cancelled = cm.cancel(action.action_id)
    assert cancelled is not None
    assert cancelled.status == "cancelled"
    assert cm.active_action is None


def test_user_data_or_sg_change_invalidates_create_confirmation() -> None:
    cm = ConfirmationManager()
    params = {
        "instance_type": "t3.micro",
        "ami_id": "ami-0123456789abcdef0",
        "count": 1,
        "user_data": "#!/bin/bash\necho hello",
        "security_group_ids": ["sg-0123456789abcdef0"],
    }
    action = cm.stage_action("create_ec2_instance", params, "Launch with user_data")
    cm.confirm(action.action_id)

    mutated = dict(params, user_data="#!/bin/bash\nrm -rf /tmp/test")
    with pytest.raises(ConfirmationError):
        cm.require_confirmed_action("create_ec2_instance", mutated, action_id=action.action_id)
    assert action.status == "invalidated"

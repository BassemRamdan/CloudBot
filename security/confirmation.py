"""Human-in-the-loop confirmation state machine bound to exact parameter hashes."""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, Literal, Optional

from utils.helpers import utc_now_iso

OperationType = Literal[
    "create_ec2_instance",
    "terminate_ec2_instance",
    "manage_ec2_state",
    "create_security_group",
    "add_security_group_rule",
    "create_key_pair",
]
ActionStatus = Literal["pending", "confirmed", "cancelled", "executed", "invalidated"]


class ConfirmationError(Exception):
    """Raised when an operation lacks valid explicit user confirmation."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def compute_parameter_hash(operation_type: str, parameters: Dict[str, Any]) -> str:
    """Compute a deterministic SHA-256 digest of an operation and its validated parameters."""
    payload = {
        "operation_type": operation_type,
        "parameters": parameters,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass
class PendingAction:
    """Represents a validated destructive/provisioning action awaiting or holding confirmation."""

    action_id: str
    operation_type: OperationType
    parameters: Dict[str, Any]
    parameter_hash: str
    summary: str
    display_details: Dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=utc_now_iso)
    status: ActionStatus = "pending"


class ConfirmationManager:
    """Manages pending-action state so writes execute only after explicit human approval."""

    def __init__(self) -> None:
        self._active_action: Optional[PendingAction] = None

    @property
    def active_action(self) -> Optional[PendingAction]:
        """Return the current pending or confirmed action, if any."""
        return self._active_action

    def has_pending_action(self) -> bool:
        """Return True when an action is currently awaiting user confirmation."""
        return self._active_action is not None and self._active_action.status == "pending"

    def stage_action(
        self,
        operation_type: OperationType,
        parameters: Dict[str, Any],
        summary: str,
        display_details: Optional[Dict[str, Any]] = None,
    ) -> PendingAction:
        """Stage a new pending action, invalidating any prior unexecuted action."""
        if self._active_action is not None and self._active_action.status in {"pending", "confirmed"}:
            self._active_action.status = "invalidated"

        param_hash = compute_parameter_hash(operation_type, parameters)
        action = PendingAction(
            action_id=uuid.uuid4().hex[:12],
            operation_type=operation_type,
            parameters=parameters,
            parameter_hash=param_hash,
            summary=summary,
            display_details=display_details or dict(parameters),
            status="pending",
        )
        self._active_action = action
        return action

    def confirm(
        self,
        action_id: str,
        expected_operation: Optional[OperationType] = None,
        expected_parameters: Optional[Dict[str, Any]] = None,
    ) -> PendingAction:
        """Explicitly approve the active pending action (called only by UI/user handler)."""
        action = self._active_action
        if action is None:
            raise ConfirmationError("There is no pending action to confirm.")

        if action.action_id != action_id:
            raise ConfirmationError(
                "Confirmation ID does not match the active pending action; approval rejected."
            )

        if action.status != "pending":
            raise ConfirmationError(
                f"Action '{action_id}' cannot be confirmed because its status is '{action.status}'."
            )

        if expected_operation is not None and action.operation_type != expected_operation:
            action.status = "invalidated"
            raise ConfirmationError(
                "Operation type changed since confirmation was requested; previous confirmation invalidated."
            )

        if expected_parameters is not None:
            expected_hash = compute_parameter_hash(action.operation_type, expected_parameters)
            if expected_hash != action.parameter_hash:
                action.status = "invalidated"
                raise ConfirmationError(
                    "Operation parameters changed; previous confirmation has been invalidated."
                )

        action.status = "confirmed"
        return action

    def require_confirmed_action(
        self,
        operation_type: OperationType,
        parameters: Dict[str, Any],
        action_id: Optional[str] = None,
    ) -> PendingAction:
        """Verify an action is explicitly confirmed for the exact operation and parameters."""
        action = self._active_action
        if action is None:
            raise ConfirmationError(
                f"Operation '{operation_type}' requires explicit user confirmation before execution."
            )

        if action_id is not None and action.action_id != action_id:
            raise ConfirmationError("Confirmed action ID mismatch; execution blocked.")

        if action.operation_type != operation_type:
            action.status = "invalidated"
            raise ConfirmationError(
                "Active confirmation belongs to a different operation; previous confirmation invalidated."
            )

        expected_hash = compute_parameter_hash(operation_type, parameters)
        if action.parameter_hash != expected_hash:
            action.status = "invalidated"
            raise ConfirmationError(
                "Action parameters changed after confirmation; previous confirmation invalidated. "
                "Please review and confirm the updated parameters."
            )

        if action.status != "confirmed":
            raise ConfirmationError(
                f"Operation '{operation_type}' has not been confirmed by the user (status={action.status})."
            )

        return action

    def mark_executed(self, action_id: str) -> None:
        """Mark a confirmed action as executed and clear it from active pending state."""
        if self._active_action is not None and self._active_action.action_id == action_id:
            self._active_action.status = "executed"
            self._active_action = None

    def cancel(self, action_id: Optional[str] = None) -> Optional[PendingAction]:
        """Cancel the current pending or confirmed action."""
        action = self._active_action
        if action is None:
            return None
        if action_id is not None and action.action_id != action_id:
            raise ConfirmationError("Action ID does not match the active pending action.")
        action.status = "cancelled"
        self._active_action = None
        return action

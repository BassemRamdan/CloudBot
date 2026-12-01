"""High-level EC2 lifecycle, Security Group, and Key Pair orchestration."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from aws.aws_exceptions import InvalidResourceError
from aws.ec2_manager import EC2Manager
from security.confirmation import ConfirmationManager, PendingAction
from security.policy_validator import PolicyValidator
from utils.helpers import is_valid_instance_id, truncate_text


class InstanceManager:
    """Coordinates policy validation, pending-action staging, and EC2 execution."""

    def __init__(
        self,
        ec2_manager: Optional[EC2Manager] = None,
        policy_validator: Optional[PolicyValidator] = None,
    ) -> None:
        self.ec2_manager = ec2_manager or EC2Manager()
        self.policy_validator = policy_validator or self.ec2_manager.policy_validator

    def list_formatted_instances(self, state_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        """List instances formatted for agent tools and UI tables."""
        return self.ec2_manager.list_instances(state_filter=state_filter)

    def resolve_instance(self, identifier: str) -> List[Dict[str, Any]]:
        """Resolve an instance by exact ID or case-insensitive substring match on Name tag."""
        query = (identifier or "").strip()
        if not query:
            return []

        if is_valid_instance_id(query):
            return [self.ec2_manager.get_instance_details(query)]

        all_instances = self.ec2_manager.list_instances(state_filter="all")
        lowered = query.lower()
        return [
            inst
            for inst in all_instances
            if lowered in inst.get("name", "").lower() or lowered == inst.get("instance_id", "").lower()
        ]

    def stage_create_instance(
        self,
        confirmation_manager: ConfirmationManager,
        instance_type: str = "t3.micro",
        ami_id: Optional[str] = None,
        instance_name: Optional[str] = None,
        count: Any = 1,
        extra_tags: Optional[Dict[str, str]] = None,
        user_data: Optional[str] = None,
        security_group_ids: Optional[Sequence[str]] = None,
        key_name: Optional[str] = None,
    ) -> PendingAction:
        """Validate creation parameters (including user_data & SGs) and stage approval."""
        validated = self.policy_validator.validate_create_request(
            instance_type=instance_type,
            ami_id=ami_id,
            instance_name=instance_name,
            count=count,
            extra_tags=extra_tags,
            user_data=user_data,
            security_group_ids=security_group_ids,
            key_name=key_name,
        )
        ami_info = self.ec2_manager.validate_ami(validated.ami_id)

        summary = (
            f"Launch 1x {validated.instance_type} EC2 instance named '{validated.instance_name}' "
            f"in {validated.region} using AMI {validated.ami_id}"
        )
        display_details: Dict[str, Any] = {
            "Operation": "Create EC2 Instance",
            "Instance Name": validated.instance_name,
            "Instance Type": validated.instance_type,
            "Instance Count": validated.count,
            "Region": validated.region,
            "AMI ID": validated.ami_id,
            "AMI Name": ami_info.get("name") or "(verified)",
            "Security Groups": ", ".join(validated.security_group_ids) if validated.security_group_ids else "(default VPC SG)",
            "Key Pair": validated.key_name or "(none)",
            "User Data": truncate_text(validated.user_data, 240) if validated.user_data else "(none)",
            "Tags": validated.tags,
        }
        return confirmation_manager.stage_action(
            operation_type="create_ec2_instance",
            parameters=validated.to_dict(),
            summary=summary,
            display_details=display_details,
        )

    def stage_lifecycle_action(
        self,
        confirmation_manager: ConfirmationManager,
        instance_id: str,
        action: str,
    ) -> PendingAction:
        """Validate start/stop/reboot action against live instance state and stage approval."""
        validated = self.policy_validator.validate_lifecycle_request(instance_id, action)
        details = self.ec2_manager.get_instance_details(validated.instance_id)
        current_state = details["state"]

        if current_state == "terminated":
            raise InvalidResourceError(
                f"Instance '{validated.instance_id}' is terminated and cannot be {validated.action}ed.",
                error_code="IncorrectInstanceState",
            )
        if validated.action == "start" and current_state == "running":
            raise InvalidResourceError(
                f"Instance '{validated.instance_id}' is already running.",
                error_code="IncorrectInstanceState",
            )
        if validated.action == "stop" and current_state == "stopped":
            raise InvalidResourceError(
                f"Instance '{validated.instance_id}' is already stopped.",
                error_code="IncorrectInstanceState",
            )
        if validated.action == "reboot" and current_state != "running":
            raise InvalidResourceError(
                f"Instance '{validated.instance_id}' is '{current_state}'; it must be 'running' to reboot.",
                error_code="IncorrectInstanceState",
            )

        summary = (
            f"{validated.action.title()} EC2 instance {details['instance_id']} "
            f"(Name='{details['name']}', Current State={current_state})"
        )
        display_details = {
            "Operation": f"{validated.action.title()} EC2 Instance",
            "Instance ID": details["instance_id"],
            "Instance Name": details["name"],
            "Instance Type": details["instance_type"],
            "Current State": current_state,
            "Public IP": details["public_ip"],
            "Availability Zone": details["availability_zone"],
        }
        return confirmation_manager.stage_action(
            operation_type="manage_ec2_state",
            parameters=validated.to_dict(),
            summary=summary,
            display_details=display_details,
        )

    def stage_terminate_instance(
        self,
        confirmation_manager: ConfirmationManager,
        instance_id: str,
    ) -> PendingAction:
        """Validate termination target, inspect live instance details, and stage confirmation."""
        validated = self.policy_validator.validate_terminate_request(instance_id)
        details = self.ec2_manager.get_instance_details(validated.instance_id)
        if details["state"] == "terminated":
            raise InvalidResourceError(
                f"Instance '{validated.instance_id}' is already terminated.",
                error_code="InstanceAlreadyTerminated",
            )

        summary = (
            f"Terminate EC2 instance {details['instance_id']} "
            f"(Name='{details['name']}', Type={details['instance_type']}, State={details['state']})"
        )
        display_details = {
            "Operation": "Terminate EC2 Instance",
            "Instance ID": details["instance_id"],
            "Instance Name": details["name"],
            "Instance Type": details["instance_type"],
            "Current State": details["state"],
            "Public IP": details["public_ip"],
            "Private IP": details["private_ip"],
            "Availability Zone": details["availability_zone"],
            "Tags": details["tags"],
        }
        return confirmation_manager.stage_action(
            operation_type="terminate_ec2_instance",
            parameters=validated.to_dict(),
            summary=summary,
            display_details=display_details,
        )

    def stage_create_security_group(
        self,
        confirmation_manager: ConfirmationManager,
        group_name: str,
        description: str,
        vpc_id: Optional[str] = None,
        ingress_rules: Optional[List[Dict[str, Any]]] = None,
    ) -> PendingAction:
        """Validate Security Group parameters and initial inbound rules, then stage approval."""
        validated = self.policy_validator.validate_create_security_group_request(
            group_name=group_name,
            description=description,
            vpc_id=vpc_id,
            ingress_rules=ingress_rules,
        )
        rules_desc = (
            "; ".join(
                f"{r['protocol'].upper()} {r['from_port']}-{r['to_port']} from {r['cidr_ip']}"
                for r in validated.ingress_rules
            )
            if validated.ingress_rules
            else "(no initial inbound rules)"
        )
        summary = f"Create Security Group '{validated.group_name}' in {validated.region}"
        display_details = {
            "Operation": "Create Security Group",
            "Group Name": validated.group_name,
            "Description": validated.description,
            "VPC ID": validated.vpc_id or "(default VPC)",
            "Inbound Rules": rules_desc,
            "Tags": validated.tags,
        }
        return confirmation_manager.stage_action(
            operation_type="create_security_group",
            parameters=validated.to_dict(),
            summary=summary,
            display_details=display_details,
        )

    def stage_add_security_group_rule(
        self,
        confirmation_manager: ConfirmationManager,
        group_id: str,
        protocol: str = "tcp",
        from_port: Any = 80,
        to_port: Any = None,
        cidr_ip: str = "0.0.0.0/0",
        description: str = "",
    ) -> PendingAction:
        """Validate inbound Security Group rule and verify target group exists before staging."""
        validated = self.policy_validator.validate_add_security_group_rule_request(
            group_id=group_id,
            protocol=protocol,
            from_port=from_port,
            to_port=to_port,
            cidr_ip=cidr_ip,
            description=description,
        )
        groups = self.ec2_manager.list_security_groups(validated.group_id)
        if not groups:
            raise InvalidResourceError(
                f"Security Group '{validated.group_id}' was not found.",
                error_code="InvalidGroup.NotFound",
            )
        sg = groups[0]
        summary = (
            f"Add {validated.protocol.upper()} {validated.from_port}-{validated.to_port} "
            f"from {validated.cidr_ip} to Security Group {sg['group_id']} ({sg['group_name']})"
        )
        display_details = {
            "Operation": "Add Security Group Inbound Rule",
            "Security Group ID": sg["group_id"],
            "Security Group Name": sg["group_name"],
            "Protocol": validated.protocol.upper(),
            "Port Range": (
                str(validated.from_port)
                if validated.from_port == validated.to_port
                else f"{validated.from_port}-{validated.to_port}"
            ),
            "Source CIDR": validated.cidr_ip,
            "Rule Description": validated.description or "(none)",
        }
        return confirmation_manager.stage_action(
            operation_type="add_security_group_rule",
            parameters=validated.to_dict(),
            summary=summary,
            display_details=display_details,
        )

    def stage_create_key_pair(
        self,
        confirmation_manager: ConfirmationManager,
        key_name: str,
    ) -> PendingAction:
        """Validate Key Pair name and stage creation for explicit approval."""
        validated = self.policy_validator.validate_create_key_pair_request(key_name)
        summary = f"Create EC2 SSH Key Pair '{validated.key_name}'"
        display_details = {
            "Operation": "Create EC2 Key Pair",
            "Key Name": validated.key_name,
            "Tags": validated.tags,
        }
        return confirmation_manager.stage_action(
            operation_type="create_key_pair",
            parameters=validated.to_dict(),
            summary=summary,
            display_details=display_details,
        )

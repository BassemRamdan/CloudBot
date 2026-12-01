"""Boto3 EC2 operations with policy validation, confirmation checks, and logging."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence

from aws.aws_client import AWSClientFactory
from aws.aws_exceptions import CloudBotAWSError, InvalidResourceError, translate_boto_error
from config.settings import Settings, get_settings
from security.confirmation import ConfirmationManager, PendingAction
from security.policy_validator import PolicyValidator
from utils.helpers import (
    dict_to_aws_tags,
    is_valid_ami_id,
    is_valid_instance_id,
    is_valid_security_group_id,
    normalize_tags,
)
from utils.logger import ActivityLogger


def format_instance(instance: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize a raw Boto3 EC2 instance dictionary into a clean schema."""
    tags = normalize_tags(instance.get("Tags"))
    state_obj = instance.get("State") or {}
    placement = instance.get("Placement") or {}
    launch_time = instance.get("LaunchTime")
    launch_str = (
        launch_time.isoformat()
        if isinstance(launch_time, datetime)
        else (str(launch_time) if launch_time else "")
    )
    security_groups = [
        {
            "group_id": sg.get("GroupId", ""),
            "group_name": sg.get("GroupName", ""),
        }
        for sg in (instance.get("SecurityGroups") or [])
    ]

    return {
        "instance_id": instance.get("InstanceId", ""),
        "name": tags.get("Name", "(unnamed)"),
        "instance_type": instance.get("InstanceType", ""),
        "state": state_obj.get("Name", "unknown"),
        "public_ip": instance.get("PublicIpAddress") or "-",
        "private_ip": instance.get("PrivateIpAddress") or "-",
        "availability_zone": placement.get("AvailabilityZone", ""),
        "ami_id": instance.get("ImageId", ""),
        "key_name": instance.get("KeyName") or "-",
        "vpc_id": instance.get("VpcId") or "-",
        "subnet_id": instance.get("SubnetId") or "-",
        "launch_time": launch_str,
        "security_groups": security_groups,
        "tags": tags,
    }


def _format_ip_permissions(perms: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Normalize Security Group IpPermissions into concise readable rule dicts."""
    formatted: List[Dict[str, Any]] = []
    for perm in perms or []:
        proto = perm.get("IpProtocol", "-1")
        from_port = perm.get("FromPort")
        to_port = perm.get("ToPort")
        cidrs = [
            {"cidr": r.get("CidrIp", ""), "description": r.get("Description", "")}
            for r in (perm.get("IpRanges") or [])
        ]
        groups = [g.get("GroupId", "") for g in (perm.get("UserIdGroupPairs") or [])]
        formatted.append(
            {
                "protocol": "all" if proto == "-1" else proto,
                "from_port": from_port,
                "to_port": to_port,
                "ipv4_ranges": cidrs,
                "source_groups": groups,
            }
        )
    return formatted


def format_security_group(sg: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize a raw Boto3 EC2 Security Group into a clean schema."""
    return {
        "group_id": sg.get("GroupId", ""),
        "group_name": sg.get("GroupName", ""),
        "description": sg.get("Description", ""),
        "vpc_id": sg.get("VpcId", "-"),
        "inbound_rules": _format_ip_permissions(sg.get("IpPermissions") or []),
        "outbound_rules": _format_ip_permissions(sg.get("IpPermissionsEgress") or []),
        "tags": normalize_tags(sg.get("Tags")),
    }


def _build_aws_ip_permissions(rules: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Convert validated ingress rule dicts into Boto3 IpPermissions format."""
    permissions: List[Dict[str, Any]] = []
    for rule in rules:
        ip_range: Dict[str, Any] = {"CidrIp": rule["cidr_ip"]}
        if rule.get("description"):
            ip_range["Description"] = rule["description"]
        permissions.append(
            {
                "IpProtocol": rule["protocol"],
                "FromPort": int(rule["from_port"]),
                "ToPort": int(rule["to_port"]),
                "IpRanges": [ip_range],
            }
        )
    return permissions


class EC2Manager:
    """Handles validated Amazon EC2 API interactions via Boto3."""

    def __init__(
        self,
        client_factory: Optional[AWSClientFactory] = None,
        settings: Optional[Settings] = None,
        activity_logger: Optional[ActivityLogger] = None,
        policy_validator: Optional[PolicyValidator] = None,
        ec2_client: Any = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.client_factory = client_factory or AWSClientFactory(self.settings)
        self.activity_logger = activity_logger or ActivityLogger()
        self.policy_validator = policy_validator or PolicyValidator(self.settings)
        self._ec2_client = ec2_client

    def _client(self) -> Any:
        """Return an injected EC2 client (for testing) or create one via factory."""
        if self._ec2_client is not None:
            return self._ec2_client
        return self.client_factory.get_ec2_client()

    # ------------------------------------------------------------------
    # Read-only EC2 instance & resource discovery
    # ------------------------------------------------------------------

    def list_instances(self, state_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        """List EC2 instances in the configured region, optionally filtered by state."""
        filters = []
        if state_filter and state_filter.strip() and state_filter.lower() != "all":
            filters.append(
                {
                    "Name": "instance-state-name",
                    "Values": [state_filter.strip().lower()],
                }
            )

        try:
            ec2 = self._client()
            paginator = ec2.get_paginator("describe_instances")
            page_kwargs: Dict[str, Any] = {"Filters": filters} if filters else {}
            instances: List[Dict[str, Any]] = []
            for page in paginator.paginate(**page_kwargs):
                for reservation in page.get("Reservations", []):
                    for raw_inst in reservation.get("Instances", []):
                        instances.append(format_instance(raw_inst))

            self.activity_logger.log_event(
                operation_type="DESCRIBE_INSTANCES",
                status="SUCCESS",
                details=f"Retrieved {len(instances)} instance(s) (filter={state_filter or 'all'}).",
            )
            return instances
        except Exception as exc:
            err = translate_boto_error(exc, operation="list_instances")
            self.activity_logger.log_event(
                operation_type="DESCRIBE_INSTANCES",
                status="FAILED",
                details="Failed to list EC2 instances.",
                error=err.message,
            )
            raise err from exc

    def get_instance_details(self, instance_id: str) -> Dict[str, Any]:
        """Retrieve detailed metadata for a single validated EC2 instance ID."""
        clean_id = (instance_id or "").strip()
        if not is_valid_instance_id(clean_id):
            raise InvalidResourceError(
                f"Invalid EC2 instance ID format: '{instance_id}'. Expected format like 'i-0123456789abcdef0'.",
                error_code="InvalidInstanceID.Malformed",
            )

        try:
            ec2 = self._client()
            response = ec2.describe_instances(InstanceIds=[clean_id])
            reservations = response.get("Reservations", [])
            for reservation in reservations:
                for raw_inst in reservation.get("Instances", []):
                    formatted = format_instance(raw_inst)
                    self.activity_logger.log_event(
                        operation_type="GET_INSTANCE_DETAILS",
                        status="SUCCESS",
                        instance_id=clean_id,
                        details=f"State={formatted['state']}, Type={formatted['instance_type']}",
                    )
                    return formatted

            raise InvalidResourceError(
                f"EC2 instance '{clean_id}' was not found in region {self.settings.aws_region}.",
                error_code="InvalidInstanceID.NotFound",
            )
        except Exception as exc:
            err = translate_boto_error(exc, operation=f"get_instance_details({clean_id})")
            self.activity_logger.log_event(
                operation_type="GET_INSTANCE_DETAILS",
                status="FAILED",
                instance_id=clean_id,
                details="Failed to retrieve instance details.",
                error=err.message,
            )
            raise err from exc

    def validate_ami(self, ami_id: str) -> Dict[str, Any]:
        """Verify that an AMI ID is syntactically valid and available in the active region."""
        clean_ami = (ami_id or "").strip()
        if not is_valid_ami_id(clean_ami):
            raise InvalidResourceError(
                f"Invalid AMI ID format: '{ami_id}'. Expected format like 'ami-0123456789abcdef0'. "
                "Configure a valid AMI_ID in .env for your AWS_REGION.",
                error_code="InvalidAMIID.Malformed",
            )

        try:
            ec2 = self._client()
            response = ec2.describe_images(ImageIds=[clean_ami])
            images = response.get("Images", [])
            if not images:
                raise InvalidResourceError(
                    f"AMI '{clean_ami}' was not found in region {self.settings.aws_region}.",
                    error_code="InvalidAMIID.NotFound",
                )
            image = images[0]
            state = image.get("State", "unknown")
            if state != "available":
                raise InvalidResourceError(
                    f"AMI '{clean_ami}' exists but is in state '{state}' (expected 'available').",
                    error_code="InvalidAMIID.Unavailable",
                )
            return {
                "ami_id": image.get("ImageId", clean_ami),
                "name": image.get("Name", ""),
                "architecture": image.get("Architecture", ""),
                "state": state,
                "platform_details": image.get("PlatformDetails", ""),
            }
        except Exception as exc:
            raise translate_boto_error(exc, operation=f"validate_ami({clean_ami})") from exc

    def find_amis(self, os_family: str = "amazon-linux-2023", limit: int = 5) -> List[Dict[str, Any]]:
        """Discover recent official x86_64 AMIs in the active AWS region."""
        normalized = (os_family or "amazon-linux-2023").strip().lower()
        if "ubuntu" in normalized:
            owners = ["099720109477"]
            name_pattern = "ubuntu/images/hvm-ssd*/ubuntu-*-amd64-server-*"
        elif "2" in normalized and "2023" not in normalized:
            owners = ["amazon"]
            name_pattern = "amzn2-ami-hvm-*-x86_64-gp2"
        else:
            owners = ["amazon"]
            name_pattern = "al2023-ami-2023*-kernel-*-x86_64"

        try:
            ec2 = self._client()
            response = ec2.describe_images(
                Owners=owners,
                Filters=[
                    {"Name": "name", "Values": [name_pattern]},
                    {"Name": "state", "Values": ["available"]},
                    {"Name": "architecture", "Values": ["x86_64"]},
                ],
            )
            images = sorted(
                response.get("Images", []),
                key=lambda img: img.get("CreationDate", ""),
                reverse=True,
            )[: max(1, min(10, int(limit)))]

            results = [
                {
                    "ami_id": img.get("ImageId", ""),
                    "name": img.get("Name", ""),
                    "creation_date": img.get("CreationDate", ""),
                    "architecture": img.get("Architecture", ""),
                    "description": img.get("Description", ""),
                }
                for img in images
            ]
            self.activity_logger.log_event(
                operation_type="FIND_AMIS",
                status="SUCCESS",
                details=f"Found {len(results)} AMI(s) matching '{os_family}'.",
            )
            return results
        except Exception as exc:
            err = translate_boto_error(exc, operation=f"find_amis({os_family})")
            self.activity_logger.log_event(
                operation_type="FIND_AMIS",
                status="FAILED",
                details=f"Failed to search AMIs for '{os_family}'.",
                error=err.message,
            )
            raise err from exc

    def list_security_groups(self, identifier: Optional[str] = None) -> List[Dict[str, Any]]:
        """List EC2 Security Groups in the active region, optionally filtered by ID or name."""
        try:
            ec2 = self._client()
            query = (identifier or "").strip()
            kwargs: Dict[str, Any] = {}
            if query:
                if is_valid_security_group_id(query):
                    kwargs["GroupIds"] = [query]
                else:
                    kwargs["Filters"] = [{"Name": "group-name", "Values": [f"*{query}*"]}]

            response = ec2.describe_security_groups(**kwargs)
            groups = [format_security_group(sg) for sg in response.get("SecurityGroups", [])]
            self.activity_logger.log_event(
                operation_type="DESCRIBE_SECURITY_GROUPS",
                status="SUCCESS",
                details=f"Retrieved {len(groups)} security group(s).",
            )
            return groups
        except Exception as exc:
            err = translate_boto_error(exc, operation="list_security_groups")
            self.activity_logger.log_event(
                operation_type="DESCRIBE_SECURITY_GROUPS",
                status="FAILED",
                details="Failed to list security groups.",
                error=err.message,
            )
            raise err from exc

    def list_key_pairs(self) -> List[Dict[str, Any]]:
        """List EC2 SSH key pairs in the active region."""
        try:
            ec2 = self._client()
            response = ec2.describe_key_pairs()
            keys = [
                {
                    "key_pair_id": kp.get("KeyPairId", ""),
                    "key_name": kp.get("KeyName", ""),
                    "key_type": kp.get("KeyType", ""),
                    "fingerprint": kp.get("KeyFingerprint", ""),
                    "tags": normalize_tags(kp.get("Tags")),
                }
                for kp in response.get("KeyPairs", [])
            ]
            self.activity_logger.log_event(
                operation_type="DESCRIBE_KEY_PAIRS",
                status="SUCCESS",
                details=f"Retrieved {len(keys)} key pair(s).",
            )
            return keys
        except Exception as exc:
            err = translate_boto_error(exc, operation="list_key_pairs")
            self.activity_logger.log_event(
                operation_type="DESCRIBE_KEY_PAIRS",
                status="FAILED",
                details="Failed to list key pairs.",
                error=err.message,
            )
            raise err from exc

    def list_ebs_volumes(self) -> List[Dict[str, Any]]:
        """List EBS volumes and their instance attachments in the active region."""
        try:
            ec2 = self._client()
            response = ec2.describe_volumes()
            volumes = []
            for vol in response.get("Volumes", []):
                attachments = [
                    {
                        "instance_id": att.get("InstanceId", ""),
                        "device": att.get("Device", ""),
                        "state": att.get("State", ""),
                        "delete_on_termination": att.get("DeleteOnTermination", False),
                    }
                    for att in (vol.get("Attachments") or [])
                ]
                volumes.append(
                    {
                        "volume_id": vol.get("VolumeId", ""),
                        "size_gb": vol.get("Size", 0),
                        "volume_type": vol.get("VolumeType", ""),
                        "state": vol.get("State", ""),
                        "availability_zone": vol.get("AvailabilityZone", ""),
                        "encrypted": vol.get("Encrypted", False),
                        "attachments": attachments,
                        "tags": normalize_tags(vol.get("Tags")),
                    }
                )
            self.activity_logger.log_event(
                operation_type="DESCRIBE_EBS_VOLUMES",
                status="SUCCESS",
                details=f"Retrieved {len(volumes)} EBS volume(s).",
            )
            return volumes
        except Exception as exc:
            err = translate_boto_error(exc, operation="list_ebs_volumes")
            self.activity_logger.log_event(
                operation_type="DESCRIBE_EBS_VOLUMES",
                status="FAILED",
                details="Failed to list EBS volumes.",
                error=err.message,
            )
            raise err from exc

    # ------------------------------------------------------------------
    # Confirmation-gated EC2 write operations
    # ------------------------------------------------------------------

    def create_instance(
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
        action_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create one validated EC2 instance after verifying explicit user confirmation."""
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
        confirmed: PendingAction = confirmation_manager.require_confirmed_action(
            operation_type="create_ec2_instance",
            parameters=validated.to_dict(),
            action_id=action_id,
        )

        # Verify AMI availability in AWS before launching
        self.validate_ami(validated.ami_id)

        try:
            ec2 = self._client()
            if validated.security_group_ids:
                ec2.describe_security_groups(GroupIds=list(validated.security_group_ids))

            run_kwargs: Dict[str, Any] = {
                "ImageId": validated.ami_id,
                "InstanceType": validated.instance_type,
                "MinCount": 1,
                "MaxCount": 1,
                "TagSpecifications": [
                    {
                        "ResourceType": "instance",
                        "Tags": dict_to_aws_tags(validated.tags),
                    }
                ],
            }
            if validated.user_data:
                run_kwargs["UserData"] = validated.user_data
            if validated.security_group_ids:
                run_kwargs["SecurityGroupIds"] = list(validated.security_group_ids)
            if validated.key_name:
                run_kwargs["KeyName"] = validated.key_name

            response = ec2.run_instances(**run_kwargs)
            instances = response.get("Instances", [])
            if len(instances) != 1:
                raise CloudBotAWSError(
                    f"Unexpected EC2 RunInstances response count: {len(instances)} (expected 1).",
                    error_code="UnexpectedRunInstancesResponse",
                )

            created = format_instance(instances[0])
            confirmation_manager.mark_executed(confirmed.action_id)
            self.activity_logger.log_event(
                operation_type="CREATE_INSTANCE",
                status="SUCCESS",
                instance_id=created["instance_id"],
                details=(
                    f"Created {created['instance_type']} (AMI={created['ami_id']}, "
                    f"Name={created['name']}, UserData={'yes' if validated.user_data else 'no'}, "
                    f"SGs={list(validated.security_group_ids) or 'default'})"
                ),
                metadata={"tags": validated.tags},
            )
            return created
        except Exception as exc:
            err = translate_boto_error(exc, operation="create_instance")
            self.activity_logger.log_event(
                operation_type="CREATE_INSTANCE",
                status="FAILED",
                details=f"Failed to create {validated.instance_type} instance.",
                error=err.message,
            )
            raise err from exc

    def manage_instance_state(
        self,
        confirmation_manager: ConfirmationManager,
        instance_id: str,
        action: str,
        action_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Start, stop, or reboot a single validated EC2 instance after explicit confirmation."""
        validated = self.policy_validator.validate_lifecycle_request(instance_id, action)
        confirmed: PendingAction = confirmation_manager.require_confirmed_action(
            operation_type="manage_ec2_state",
            parameters=validated.to_dict(),
            action_id=action_id,
        )

        existing = self.get_instance_details(validated.instance_id)
        current_state = existing["state"]
        if current_state == "terminated":
            raise InvalidResourceError(
                f"EC2 instance '{validated.instance_id}' is terminated and cannot be {validated.action}ed.",
                error_code="IncorrectInstanceState",
            )
        if validated.action == "start" and current_state == "running":
            raise InvalidResourceError(
                f"EC2 instance '{validated.instance_id}' is already running.",
                error_code="IncorrectInstanceState",
            )
        if validated.action == "stop" and current_state == "stopped":
            raise InvalidResourceError(
                f"EC2 instance '{validated.instance_id}' is already stopped.",
                error_code="IncorrectInstanceState",
            )
        if validated.action == "reboot" and current_state != "running":
            raise InvalidResourceError(
                f"EC2 instance '{validated.instance_id}' is '{current_state}'; it must be 'running' to reboot.",
                error_code="IncorrectInstanceState",
            )

        try:
            ec2 = self._client()
            if validated.action == "start":
                resp = ec2.start_instances(InstanceIds=[validated.instance_id])
                changes = (resp.get("StartingInstances") or [{}])[0]
                next_state = (changes.get("CurrentState") or {}).get("Name", "pending")
            elif validated.action == "stop":
                resp = ec2.stop_instances(InstanceIds=[validated.instance_id])
                changes = (resp.get("StoppingInstances") or [{}])[0]
                next_state = (changes.get("CurrentState") or {}).get("Name", "stopping")
            else:
                ec2.reboot_instances(InstanceIds=[validated.instance_id])
                next_state = "rebooting"

            result = {
                "instance_id": validated.instance_id,
                "action": validated.action,
                "previous_state": current_state,
                "current_state": next_state,
                "name": existing.get("name", "(unnamed)"),
            }
            confirmation_manager.mark_executed(confirmed.action_id)
            self.activity_logger.log_event(
                operation_type=f"{validated.action.upper()}_INSTANCE",
                status="SUCCESS",
                instance_id=validated.instance_id,
                details=f"{current_state} -> {next_state}",
            )
            return result
        except Exception as exc:
            err = translate_boto_error(exc, operation=f"{validated.action}_instance({validated.instance_id})")
            self.activity_logger.log_event(
                operation_type=f"{validated.action.upper()}_INSTANCE",
                status="FAILED",
                instance_id=validated.instance_id,
                details=f"Failed to {validated.action} instance.",
                error=err.message,
            )
            raise err from exc

    def terminate_instance(
        self,
        confirmation_manager: ConfirmationManager,
        instance_id: str,
        action_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Terminate a single validated EC2 instance after explicit user confirmation."""
        validated = self.policy_validator.validate_terminate_request(instance_id)
        confirmed: PendingAction = confirmation_manager.require_confirmed_action(
            operation_type="terminate_ec2_instance",
            parameters=validated.to_dict(),
            action_id=action_id,
        )

        existing = self.get_instance_details(validated.instance_id)
        if existing["state"] == "terminated":
            raise InvalidResourceError(
                f"EC2 instance '{validated.instance_id}' is already terminated.",
                error_code="InstanceAlreadyTerminated",
            )

        try:
            ec2 = self._client()
            response = ec2.terminate_instances(InstanceIds=[validated.instance_id])
            terminating = response.get("TerminatingInstances", [])
            if not terminating:
                raise CloudBotAWSError(
                    f"AWS did not confirm termination state for '{validated.instance_id}'.",
                    error_code="UnexpectedTerminateResponse",
                )

            item = terminating[0]
            result = {
                "instance_id": item.get("InstanceId", validated.instance_id),
                "previous_state": (item.get("PreviousState") or {}).get("Name", existing["state"]),
                "current_state": (item.get("CurrentState") or {}).get("Name", "shutting-down"),
                "name": existing.get("name", "(unnamed)"),
                "instance_type": existing.get("instance_type", ""),
            }
            confirmation_manager.mark_executed(confirmed.action_id)
            self.activity_logger.log_event(
                operation_type="TERMINATE_INSTANCE",
                status="SUCCESS",
                instance_id=result["instance_id"],
                details=f"{result['previous_state']} -> {result['current_state']}",
            )
            return result
        except Exception as exc:
            err = translate_boto_error(exc, operation=f"terminate_instance({validated.instance_id})")
            self.activity_logger.log_event(
                operation_type="TERMINATE_INSTANCE",
                status="FAILED",
                instance_id=validated.instance_id,
                details="Failed to terminate instance.",
                error=err.message,
            )
            raise err from exc

    def create_security_group(
        self,
        confirmation_manager: ConfirmationManager,
        group_name: str,
        description: str,
        vpc_id: Optional[str] = None,
        ingress_rules: Optional[List[Dict[str, Any]]] = None,
        action_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create a tagged EC2 Security Group (with optional inbound rules) after confirmation."""
        validated = self.policy_validator.validate_create_security_group_request(
            group_name=group_name,
            description=description,
            vpc_id=vpc_id,
            ingress_rules=ingress_rules,
        )
        confirmed: PendingAction = confirmation_manager.require_confirmed_action(
            operation_type="create_security_group",
            parameters=validated.to_dict(),
            action_id=action_id,
        )

        try:
            ec2 = self._client()
            create_kwargs: Dict[str, Any] = {
                "GroupName": validated.group_name,
                "Description": validated.description,
                "TagSpecifications": [
                    {
                        "ResourceType": "security-group",
                        "Tags": dict_to_aws_tags(validated.tags),
                    }
                ],
            }
            if validated.vpc_id:
                create_kwargs["VpcId"] = validated.vpc_id

            response = ec2.create_security_group(**create_kwargs)
            group_id = response.get("GroupId", "")
            if not group_id:
                raise CloudBotAWSError(
                    "AWS did not return a Security Group ID from CreateSecurityGroup.",
                    error_code="UnexpectedCreateSecurityGroupResponse",
                )

            if validated.ingress_rules:
                ec2.authorize_security_group_ingress(
                    GroupId=group_id,
                    IpPermissions=_build_aws_ip_permissions(validated.ingress_rules),
                )

            confirmation_manager.mark_executed(confirmed.action_id)
            self.activity_logger.log_event(
                operation_type="CREATE_SECURITY_GROUP",
                status="SUCCESS",
                instance_id=group_id,
                details=(
                    f"Created SG '{validated.group_name}' "
                    f"({len(validated.ingress_rules)} initial rule(s))"
                ),
                metadata={"tags": validated.tags},
            )
            return {
                "group_id": group_id,
                "group_name": validated.group_name,
                "description": validated.description,
                "vpc_id": validated.vpc_id or "default",
                "ingress_rules": list(validated.ingress_rules),
                "tags": validated.tags,
            }
        except Exception as exc:
            err = translate_boto_error(exc, operation=f"create_security_group({validated.group_name})")
            self.activity_logger.log_event(
                operation_type="CREATE_SECURITY_GROUP",
                status="FAILED",
                details=f"Failed to create security group '{validated.group_name}'.",
                error=err.message,
            )
            raise err from exc

    def add_security_group_rule(
        self,
        confirmation_manager: ConfirmationManager,
        group_id: str,
        protocol: str = "tcp",
        from_port: Any = 80,
        to_port: Any = None,
        cidr_ip: str = "0.0.0.0/0",
        description: str = "",
        action_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Authorize a validated inbound rule on an existing Security Group after confirmation."""
        validated = self.policy_validator.validate_add_security_group_rule_request(
            group_id=group_id,
            protocol=protocol,
            from_port=from_port,
            to_port=to_port,
            cidr_ip=cidr_ip,
            description=description,
        )
        confirmed: PendingAction = confirmation_manager.require_confirmed_action(
            operation_type="add_security_group_rule",
            parameters=validated.to_dict(),
            action_id=action_id,
        )

        # Ensure target security group exists
        groups = self.list_security_groups(validated.group_id)
        if not groups:
            raise InvalidResourceError(
                f"Security Group '{validated.group_id}' was not found.",
                error_code="InvalidGroup.NotFound",
            )

        try:
            ec2 = self._client()
            rule_dict = validated.to_dict()
            ec2.authorize_security_group_ingress(
                GroupId=validated.group_id,
                IpPermissions=_build_aws_ip_permissions([rule_dict]),
            )
            confirmation_manager.mark_executed(confirmed.action_id)
            self.activity_logger.log_event(
                operation_type="ADD_SECURITY_GROUP_RULE",
                status="SUCCESS",
                instance_id=validated.group_id,
                details=(
                    f"Added {validated.protocol.upper()} {validated.from_port}-{validated.to_port} "
                    f"from {validated.cidr_ip}"
                ),
            )
            return rule_dict
        except Exception as exc:
            err = translate_boto_error(exc, operation=f"add_security_group_rule({validated.group_id})")
            self.activity_logger.log_event(
                operation_type="ADD_SECURITY_GROUP_RULE",
                status="FAILED",
                instance_id=validated.group_id,
                details="Failed to authorize security group ingress rule.",
                error=err.message,
            )
            raise err from exc

    def create_key_pair(
        self,
        confirmation_manager: ConfirmationManager,
        key_name: str,
        action_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create a tagged EC2 SSH key pair after confirmation (never logs private key material)."""
        validated = self.policy_validator.validate_create_key_pair_request(key_name)
        confirmed: PendingAction = confirmation_manager.require_confirmed_action(
            operation_type="create_key_pair",
            parameters=validated.to_dict(),
            action_id=action_id,
        )

        try:
            ec2 = self._client()
            response = ec2.create_key_pair(
                KeyName=validated.key_name,
                TagSpecifications=[
                    {
                        "ResourceType": "key-pair",
                        "Tags": dict_to_aws_tags(validated.tags),
                    }
                ],
            )
            key_pair_id = response.get("KeyPairId", "")
            fingerprint = response.get("KeyFingerprint", "")
            key_material = response.get("KeyMaterial", "")

            confirmation_manager.mark_executed(confirmed.action_id)
            self.activity_logger.log_event(
                operation_type="CREATE_KEY_PAIR",
                status="SUCCESS",
                instance_id=key_pair_id or validated.key_name,
                details=f"Created EC2 key pair '{validated.key_name}' (fingerprint={fingerprint}).",
                metadata={"tags": validated.tags},
            )
            return {
                "key_pair_id": key_pair_id,
                "key_name": response.get("KeyName", validated.key_name),
                "key_fingerprint": fingerprint,
                "key_material": key_material,
            }
        except Exception as exc:
            err = translate_boto_error(exc, operation=f"create_key_pair({validated.key_name})")
            self.activity_logger.log_event(
                operation_type="CREATE_KEY_PAIR",
                status="FAILED",
                details=f"Failed to create key pair '{validated.key_name}'.",
                error=err.message,
            )
            raise err from exc

    def get_dashboard_summary(self) -> Dict[str, Any]:
        """Return aggregated EC2 inventory counts and instance rows for the UI dashboard."""
        instances = self.list_instances(state_filter="all")
        running = sum(1 for inst in instances if inst["state"] == "running")
        stopped = sum(1 for inst in instances if inst["state"] == "stopped")
        return {
            "total": len(instances),
            "running": running,
            "stopped": stopped,
            "other": len(instances) - running - stopped,
            "instances": instances,
        }

"""Native Groq tool schemas and validated Python tool execution handlers."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from aws.aws_exceptions import CloudBotAWSError
from aws.ec2_manager import EC2Manager
from aws.instance_manager import InstanceManager
from rag.retriever import AWSKnowledgeRetriever
from security.confirmation import ConfirmationManager
from security.guardrails import GuardrailViolation

TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "create_ec2_instance",
            "description": (
                "Validate parameters and stage a pending request to launch exactly ONE EC2 instance. "
                "Supports optional user_data bootstrap script, security_group_ids (sg-...), and key_name. "
                "Only micro/small instance types are allowed. Stages a confirmation prompt in the UI."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "instance_type": {
                        "type": "string",
                        "description": "EC2 instance type from the allowlist (e.g., t3.micro, t2.micro, t3.small, t2.small).",
                    },
                    "instance_name": {
                        "type": ["string", "null"],
                        "description": "Friendly Name tag for the new EC2 instance (e.g., flask-app-server).",
                    },
                    "ami_id": {
                        "type": ["string", "null"],
                        "description": "Optional AMI ID override; leave omitted or null to use the configured AMI_ID.",
                    },
                    "user_data": {
                        "type": ["string", "null"],
                        "description": "Optional bash/cloud-init User Data startup script (e.g., #!/bin/bash...) up to 16 KB.",
                    },
                    "security_group_ids": {
                        "type": ["array", "null"],
                        "items": {"type": "string"},
                        "description": "Optional list of Security Group IDs (e.g., ['sg-0123456789abcdef0']) to attach.",
                    },
                    "key_name": {
                        "type": ["string", "null"],
                        "description": "Optional existing EC2 SSH key pair name.",
                    },
                    "count": {
                        "type": ["integer", "null"],
                        "description": "Number of instances to create. Must always be 1.",
                    },
                },
                "required": ["instance_type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "describe_ec2_instances",
            "description": "List EC2 instances in the configured AWS region, optionally filtered by state.",
            "parameters": {
                "type": "object",
                "properties": {
                    "state_filter": {
                        "type": ["string", "null"],
                        "enum": ["all", "running", "stopped", "pending", "shutting-down", "terminated", None],
                        "description": "Filter instances by lifecycle state. Defaults to 'all'.",
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_instance_details",
            "description": (
                "Retrieve detailed configuration and status for a specific EC2 instance by its "
                "instance ID (i-...) or Name tag."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "identifier": {
                        "type": "string",
                        "description": "EC2 instance ID (e.g., i-0123456789abcdef0) or Name tag substring.",
                    }
                },
                "required": ["identifier"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "manage_ec2_state",
            "description": (
                "Validate a single EC2 instance ID, verify its live state, and stage a confirmation prompt "
                "to start, stop, or reboot that instance."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "instance_id": {
                        "type": "string",
                        "description": "Exact EC2 instance ID (e.g., i-0123456789abcdef0).",
                    },
                    "action": {
                        "type": "string",
                        "enum": ["start", "stop", "reboot"],
                        "description": "Lifecycle action to perform on the instance.",
                    },
                },
                "required": ["instance_id", "action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "terminate_ec2_instance",
            "description": (
                "Validate a single EC2 instance ID, fetch its live details, and stage a pending termination "
                "confirmation for the user. Never terminates all instances and never executes without UI confirmation."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "instance_id": {
                        "type": "string",
                        "description": "Exact EC2 instance ID (e.g., i-0123456789abcdef0) to terminate.",
                    }
                },
                "required": ["instance_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "describe_security_groups",
            "description": (
                "List EC2 Security Groups and their inbound/outbound rules in the configured region, "
                "optionally filtered by Security Group ID (sg-...) or name."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "identifier": {
                        "type": ["string", "null"],
                        "description": "Optional Security Group ID (sg-...) or name filter. Omit or pass null to list all.",
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_security_group",
            "description": (
                "Validate and stage creating a tagged EC2 Security Group with optional initial inbound rules. "
                "Blocks public 0.0.0.0/0 on SSH (22) and RDP (3389). Stages a confirmation prompt in the UI."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "group_name": {
                        "type": "string",
                        "description": "Name for the new Security Group (e.g., flask-web-sg).",
                    },
                    "description": {
                        "type": "string",
                        "description": "Clear description of the Security Group purpose.",
                    },
                    "vpc_id": {
                        "type": ["string", "null"],
                        "description": "Optional VPC ID (vpc-...); omit or pass null to use the default VPC.",
                    },
                    "ingress_rules": {
                        "type": ["array", "null"],
                        "description": "Optional initial inbound rules to authorize after creation.",
                        "items": {
                            "type": "object",
                            "properties": {
                                "protocol": {"type": "string", "enum": ["tcp", "udp", "icmp"]},
                                "from_port": {"type": "integer"},
                                "to_port": {"type": ["integer", "null"]},
                                "cidr_ip": {"type": "string"},
                                "description": {"type": ["string", "null"]},
                            },
                            "required": ["protocol", "from_port", "cidr_ip"],
                        },
                    },
                },
                "required": ["group_name", "description"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_security_group_rule",
            "description": (
                "Validate and stage adding an inbound firewall rule to an existing Security Group (sg-...). "
                "Blocks 0.0.0.0/0 on SSH (22) and RDP (3389). Requires UI confirmation."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "group_id": {
                        "type": "string",
                        "description": "Target Security Group ID (e.g., sg-0123456789abcdef0).",
                    },
                    "protocol": {
                        "type": "string",
                        "enum": ["tcp", "udp", "icmp"],
                        "description": "Network protocol (tcp, udp, or icmp).",
                    },
                    "from_port": {
                        "type": "integer",
                        "description": "Starting port number (1-65535 for tcp/udp).",
                    },
                    "to_port": {
                        "type": ["integer", "null"],
                        "description": "Ending port number; defaults to from_port when omitted or null.",
                    },
                    "cidr_ip": {
                        "type": "string",
                        "description": "IPv4 CIDR block (e.g., 0.0.0.0/0 for HTTP/HTTPS or 203.0.113.10/32 for SSH).",
                    },
                    "description": {
                        "type": ["string", "null"],
                        "description": "Optional rule description.",
                    },
                },
                "required": ["group_id", "protocol", "from_port", "cidr_ip"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "describe_key_pairs",
            "description": "List existing EC2 SSH key pairs in the configured AWS region.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_key_pair",
            "description": "Validate and stage creating a tagged EC2 SSH key pair. Requires UI confirmation.",
            "parameters": {
                "type": "object",
                "properties": {
                    "key_name": {
                        "type": "string",
                        "description": "Unique name for the new EC2 key pair (e.g., cloudbot-lab-key).",
                    }
                },
                "required": ["key_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "describe_ebs_volumes",
            "description": "List Amazon EBS volumes and their EC2 instance attachments in the configured region.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_amis",
            "description": "Search recent available official x86_64 AMIs (Amazon Linux 2023, Amazon Linux 2, Ubuntu) in the region.",
            "parameters": {
                "type": "object",
                "properties": {
                    "os_family": {
                        "type": ["string", "null"],
                        "enum": ["amazon-linux-2023", "amazon-linux-2", "ubuntu", None],
                        "description": "Operating system family to search. Defaults to amazon-linux-2023.",
                    },
                    "limit": {
                        "type": ["integer", "null"],
                        "description": "Maximum number of AMIs to return (1-10).",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_aws_knowledge",
            "description": (
                "Search the official AWS documentation knowledge base (EC2, instance types, AMIs, "
                "EBS, security groups, lifecycle, pricing, security best practices) to answer questions "
                "or support instance type recommendations."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Natural-language search query about AWS EC2 concepts or best practices.",
                    },
                    "top_k": {
                        "type": ["integer", "null"],
                        "description": "Maximum number of relevant document chunks to retrieve (1-8).",
                    },
                },
                "required": ["query"],
            },
        },
    },
]


class ToolExecutor:
    """Executes validated Python functions corresponding to native Groq tools."""

    def __init__(
        self,
        ec2_manager: Optional[EC2Manager] = None,
        instance_manager: Optional[InstanceManager] = None,
        retriever: Optional[AWSKnowledgeRetriever] = None,
    ) -> None:
        self.ec2_manager = ec2_manager or EC2Manager()
        self.instance_manager = instance_manager or InstanceManager(self.ec2_manager)
        self.retriever = retriever or AWSKnowledgeRetriever()

    def execute(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        confirmation_manager: ConfirmationManager,
    ) -> Dict[str, Any]:
        """Dispatch a tool call through Python validation and return structured JSON-safe output."""
        try:
            if tool_name == "create_ec2_instance":
                return self._handle_create_ec2(arguments, confirmation_manager)
            if tool_name == "describe_ec2_instances":
                return self._handle_describe_ec2(arguments)
            if tool_name == "get_instance_details":
                return self._handle_get_details(arguments)
            if tool_name == "manage_ec2_state":
                return self._handle_manage_state(arguments, confirmation_manager)
            if tool_name == "terminate_ec2_instance":
                return self._handle_terminate_ec2(arguments, confirmation_manager)
            if tool_name == "describe_security_groups":
                return self._handle_describe_sgs(arguments)
            if tool_name == "create_security_group":
                return self._handle_create_sg(arguments, confirmation_manager)
            if tool_name == "add_security_group_rule":
                return self._handle_add_sg_rule(arguments, confirmation_manager)
            if tool_name == "describe_key_pairs":
                return self._handle_describe_key_pairs()
            if tool_name == "create_key_pair":
                return self._handle_create_key_pair(arguments, confirmation_manager)
            if tool_name == "describe_ebs_volumes":
                return self._handle_describe_volumes()
            if tool_name == "find_amis":
                return self._handle_find_amis(arguments)
            if tool_name == "search_aws_knowledge":
                return self._handle_search_knowledge(arguments)
            return {"status": "error", "error": f"Unknown tool '{tool_name}'."}
        except GuardrailViolation as exc:
            return {
                "status": "policy_blocked",
                "field": exc.field,
                "error": exc.message,
            }
        except CloudBotAWSError as exc:
            return {
                "status": "aws_error",
                "error_code": exc.error_code,
                "error": exc.message,
            }
        except Exception as exc:
            return {
                "status": "error",
                "error": str(exc),
            }

    def _handle_create_ec2(
        self,
        arguments: Dict[str, Any],
        confirmation_manager: ConfirmationManager,
    ) -> Dict[str, Any]:
        action = self.instance_manager.stage_create_instance(
            confirmation_manager=confirmation_manager,
            instance_type=arguments.get("instance_type", "t3.micro"),
            ami_id=arguments.get("ami_id") or None,
            instance_name=arguments.get("instance_name"),
            count=arguments.get("count", 1),
            user_data=arguments.get("user_data") or None,
            security_group_ids=arguments.get("security_group_ids") or None,
            key_name=arguments.get("key_name") or None,
        )
        return {
            "status": "confirmation_required",
            "action_id": action.action_id,
            "operation_type": action.operation_type,
            "summary": action.summary,
            "pending_configuration": action.display_details,
            "message": (
                "Creation parameters passed security validation and AMI verification. "
                "Waiting for explicit user confirmation in the UI before calling AWS RunInstances."
            ),
        }

    def _handle_describe_ec2(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        state_filter = arguments.get("state_filter", "all")
        instances = self.instance_manager.list_formatted_instances(state_filter=state_filter)
        return {
            "status": "success",
            "state_filter": state_filter,
            "count": len(instances),
            "instances": instances,
        }

    def _handle_get_details(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        identifier = str(arguments.get("identifier", "")).strip()
        if not identifier:
            return {"status": "error", "error": "An instance ID or Name tag is required."}

        matches = self.instance_manager.resolve_instance(identifier)
        if not matches:
            return {
                "status": "not_found",
                "identifier": identifier,
                "message": f"No EC2 instances matched '{identifier}'.",
            }
        return {
            "status": "success",
            "count": len(matches),
            "instances": matches,
        }

    def _handle_manage_state(
        self,
        arguments: Dict[str, Any],
        confirmation_manager: ConfirmationManager,
    ) -> Dict[str, Any]:
        action = self.instance_manager.stage_lifecycle_action(
            confirmation_manager=confirmation_manager,
            instance_id=arguments.get("instance_id", ""),
            action=arguments.get("action", ""),
        )
        return {
            "status": "confirmation_required",
            "action_id": action.action_id,
            "operation_type": action.operation_type,
            "summary": action.summary,
            "pending_configuration": action.display_details,
            "message": (
                "Target instance and state transition verified. Waiting for explicit user confirmation "
                "in the UI before executing."
            ),
        }

    def _handle_terminate_ec2(
        self,
        arguments: Dict[str, Any],
        confirmation_manager: ConfirmationManager,
    ) -> Dict[str, Any]:
        instance_id = arguments.get("instance_id", "")
        action = self.instance_manager.stage_terminate_instance(
            confirmation_manager=confirmation_manager,
            instance_id=instance_id,
        )
        return {
            "status": "confirmation_required",
            "action_id": action.action_id,
            "operation_type": action.operation_type,
            "summary": action.summary,
            "pending_configuration": action.display_details,
            "message": (
                "Target instance verified. Waiting for explicit user confirmation in the UI "
                "before calling AWS TerminateInstances."
            ),
        }

    def _handle_describe_sgs(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        identifier = arguments.get("identifier")
        groups = self.ec2_manager.list_security_groups(identifier=identifier)
        return {
            "status": "success",
            "count": len(groups),
            "security_groups": groups,
        }

    def _handle_create_sg(
        self,
        arguments: Dict[str, Any],
        confirmation_manager: ConfirmationManager,
    ) -> Dict[str, Any]:
        action = self.instance_manager.stage_create_security_group(
            confirmation_manager=confirmation_manager,
            group_name=arguments.get("group_name", ""),
            description=arguments.get("description", ""),
            vpc_id=arguments.get("vpc_id") or None,
            ingress_rules=arguments.get("ingress_rules") or None,
        )
        return {
            "status": "confirmation_required",
            "action_id": action.action_id,
            "operation_type": action.operation_type,
            "summary": action.summary,
            "pending_configuration": action.display_details,
            "message": (
                "Security Group parameters and rules passed guardrail checks. "
                "Waiting for explicit user confirmation in the UI before creating."
            ),
        }

    def _handle_add_sg_rule(
        self,
        arguments: Dict[str, Any],
        confirmation_manager: ConfirmationManager,
    ) -> Dict[str, Any]:
        action = self.instance_manager.stage_add_security_group_rule(
            confirmation_manager=confirmation_manager,
            group_id=arguments.get("group_id", ""),
            protocol=arguments.get("protocol", "tcp"),
            from_port=arguments.get("from_port"),
            to_port=arguments.get("to_port"),
            cidr_ip=arguments.get("cidr_ip", "0.0.0.0/0"),
            description=arguments.get("description", ""),
        )
        return {
            "status": "confirmation_required",
            "action_id": action.action_id,
            "operation_type": action.operation_type,
            "summary": action.summary,
            "pending_configuration": action.display_details,
            "message": (
                "Security Group inbound rule passed guardrail checks. "
                "Waiting for explicit user confirmation in the UI before authorizing."
            ),
        }

    def _handle_describe_key_pairs(self) -> Dict[str, Any]:
        keys = self.ec2_manager.list_key_pairs()
        return {
            "status": "success",
            "count": len(keys),
            "key_pairs": keys,
        }

    def _handle_create_key_pair(
        self,
        arguments: Dict[str, Any],
        confirmation_manager: ConfirmationManager,
    ) -> Dict[str, Any]:
        action = self.instance_manager.stage_create_key_pair(
            confirmation_manager=confirmation_manager,
            key_name=arguments.get("key_name", ""),
        )
        return {
            "status": "confirmation_required",
            "action_id": action.action_id,
            "operation_type": action.operation_type,
            "summary": action.summary,
            "pending_configuration": action.display_details,
            "message": "Key pair name validated. Waiting for explicit user confirmation in the UI.",
        }

    def _handle_describe_volumes(self) -> Dict[str, Any]:
        volumes = self.ec2_manager.list_ebs_volumes()
        return {
            "status": "success",
            "count": len(volumes),
            "volumes": volumes,
        }

    def _handle_find_amis(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        os_family = arguments.get("os_family", "amazon-linux-2023")
        limit = arguments.get("limit", 5)
        amis = self.ec2_manager.find_amis(os_family=os_family, limit=limit)
        return {
            "status": "success",
            "os_family": os_family,
            "count": len(amis),
            "amis": amis,
        }

    def _handle_search_knowledge(self, arguments: Dict[str, Any]) -> Dict[str, Any]:
        query = str(arguments.get("query", "")).strip()
        if not query:
            return {"status": "error", "error": "Search query cannot be empty."}
        raw_top_k = arguments.get("top_k", 4)
        try:
            top_k = max(1, min(8, int(raw_top_k)))
        except (TypeError, ValueError):
            top_k = 4

        results = self.retriever.retrieve(query=query, top_k=top_k)
        if not results:
            return {
                "status": "no_documents_found",
                "query": query,
                "results": [],
                "message": (
                    "No matching AWS documentation chunks were found in the local knowledge base. "
                    "Do not fabricate citations."
                ),
            }
        return {
            "status": "success",
            "query": query,
            "count": len(results),
            "results": results,
        }


def parse_tool_arguments(raw_arguments: str | Dict[str, Any] | None) -> Dict[str, Any]:
    """Safely parse JSON tool call arguments returned by the Groq API."""
    if raw_arguments is None:
        return {}
    if isinstance(raw_arguments, dict):
        return raw_arguments
    stripped = raw_arguments.strip()
    if not stripped:
        return {}
    try:
        parsed = json.loads(stripped)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}

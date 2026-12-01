"""Main CloudBot conversational AI agent orchestrating LLM, RAG, Tools, and Guardrails."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from agent.agent_state import AgentState
from agent.llm_client import GroqLLMClient, LLMClientError
from agent.prompts import SYSTEM_PROMPT
from agent.tools import TOOL_DEFINITIONS, ToolExecutor, parse_tool_arguments
from aws.ec2_manager import EC2Manager
from aws.instance_manager import InstanceManager
from rag.retriever import AWSKnowledgeRetriever
from security.confirmation import ConfirmationError
from utils.logger import ActivityLogger, get_logger

logger = get_logger("cloudbot.agent")


class CloudAgent:
    """Conversational AI Agent using native Groq tool calling and validated Python tools."""

    def __init__(
        self,
        llm_client: Optional[GroqLLMClient] = None,
        ec2_manager: Optional[EC2Manager] = None,
        retriever: Optional[AWSKnowledgeRetriever] = None,
        activity_logger: Optional[ActivityLogger] = None,
        max_tool_iterations: int = 5,
    ) -> None:
        self.llm_client = llm_client or GroqLLMClient()
        self.ec2_manager = ec2_manager or EC2Manager()
        self.instance_manager = InstanceManager(self.ec2_manager)
        self.retriever = retriever or AWSKnowledgeRetriever()
        self.activity_logger = activity_logger or ActivityLogger()
        self.tool_executor = ToolExecutor(
            ec2_manager=self.ec2_manager,
            instance_manager=self.instance_manager,
            retriever=self.retriever,
        )
        self.max_tool_iterations = max_tool_iterations

    def process_message(self, user_input: str, state: AgentState) -> Dict[str, Any]:
        """Process a user prompt through Groq tool calling, guardrails, and Python execution."""
        clean_input = (user_input or "").strip()
        if not clean_input:
            return {
                "reply": "Please enter a question or EC2 instruction.",
                "tool_events": [],
                "pending_action": state.confirmation_manager.active_action,
            }

        state.add_user_message(clean_input)
        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            *state.conversation_for_llm(),
        ]

        turn_tool_events: List[Dict[str, Any]] = []
        final_reply = ""

        try:
            for _ in range(self.max_tool_iterations):
                response = self.llm_client.chat_completion(
                    messages=messages,
                    tools=TOOL_DEFINITIONS,
                    tool_choice="auto",
                )
                choice = response.choices[0]
                assistant_msg = choice.message
                tool_calls = getattr(assistant_msg, "tool_calls", None) or []

                if not tool_calls:
                    final_reply = (getattr(assistant_msg, "content", "") or "").strip()
                    break

                # Preserve assistant tool-call message for the Groq multi-turn loop
                serialized_tool_calls = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments or "{}",
                        },
                    }
                    for tc in tool_calls
                ]
                messages.append(
                    {
                        "role": "assistant",
                        "content": getattr(assistant_msg, "content", None) or "",
                        "tool_calls": serialized_tool_calls,
                    }
                )

                for tc in tool_calls:
                    tool_name = tc.function.name
                    parsed_args = parse_tool_arguments(tc.function.arguments)
                    tool_result = self.tool_executor.execute(
                        tool_name=tool_name,
                        arguments=parsed_args,
                        confirmation_manager=state.confirmation_manager,
                    )
                    event = {
                        "tool": tool_name,
                        "arguments": parsed_args,
                        "status": tool_result.get("status", "unknown"),
                    }
                    turn_tool_events.append(event)
                    state.record_tool_event(event)

                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "name": tool_name,
                            "content": json.dumps(tool_result, ensure_ascii=False, default=str),
                        }
                    )
            else:
                final_reply = (
                    "I reached the maximum number of tool-calling steps for this request. "
                    "Please check the tool execution status or try a more specific instruction."
                )
        except LLMClientError as exc:
            logger.warning("LLM error while processing message: %s", exc.message)
            final_reply = f"⚠️ {exc.message}"
        except Exception as exc:
            logger.exception("Unexpected error in CloudAgent.process_message")
            final_reply = f"⚠️ An unexpected error occurred: {exc}"

        if not final_reply:
            final_reply = "I processed your request, but no text response was returned."

        state.add_assistant_message(
            final_reply,
            metadata={"tool_events": turn_tool_events},
        )
        return {
            "reply": final_reply,
            "tool_events": turn_tool_events,
            "pending_action": state.confirmation_manager.active_action,
        }

    def execute_confirmed_action(self, action_id: str, state: AgentState) -> Dict[str, Any]:
        """Confirm and execute the staged EC2 write operation via validated Boto3 calls."""
        cm = state.confirmation_manager
        try:
            action = cm.confirm(action_id=action_id)
        except ConfirmationError as exc:
            self.activity_logger.log_event(
                operation_type="CONFIRMATION",
                status="REJECTED",
                details=exc.message,
            )
            return {"status": "error", "message": exc.message}

        try:
            if action.operation_type == "create_ec2_instance":
                params = action.parameters
                created = self.ec2_manager.create_instance(
                    confirmation_manager=cm,
                    instance_type=params["instance_type"],
                    ami_id=params["ami_id"],
                    instance_name=params["instance_name"],
                    count=params["count"],
                    extra_tags=params["tags"],
                    user_data=params.get("user_data") or None,
                    security_group_ids=params.get("security_group_ids") or None,
                    key_name=params.get("key_name") or None,
                    action_id=action.action_id,
                )
                extras = []
                if params.get("security_group_ids"):
                    extras.append(f"SGs: `{', '.join(params['security_group_ids'])}`")
                if params.get("user_data"):
                    extras.append("User Data: `attached`")
                if params.get("key_name"):
                    extras.append(f"Key: `{params['key_name']}`")
                extra_text = f", {', '.join(extras)}" if extras else ""
                msg = (
                    f"Launched EC2 instance **{created['instance_id']}** "
                    f"(`{created['instance_type']}`, Name: `{created['name']}`, State: `{created['state']}`{extra_text})."
                )
                state.add_assistant_message(msg, metadata={"executed_action": "create_ec2_instance"})
                return {"status": "success", "message": msg, "result": created}

            if action.operation_type == "manage_ec2_state":
                params = action.parameters
                outcome = self.ec2_manager.manage_instance_state(
                    confirmation_manager=cm,
                    instance_id=params["instance_id"],
                    action=params["action"],
                    action_id=action.action_id,
                )
                msg = (
                    f"Executed **{outcome['action']}** on EC2 instance **{outcome['instance_id']}** "
                    f"(`{outcome['previous_state']}` -> `{outcome['current_state']}`)."
                )
                state.add_assistant_message(msg, metadata={"executed_action": "manage_ec2_state"})
                return {"status": "success", "message": msg, "result": outcome}

            if action.operation_type == "terminate_ec2_instance":
                params = action.parameters
                terminated = self.ec2_manager.terminate_instance(
                    confirmation_manager=cm,
                    instance_id=params["instance_id"],
                    action_id=action.action_id,
                )
                msg = (
                    f"Termination initiated for EC2 instance **{terminated['instance_id']}** "
                    f"(`{terminated['previous_state']}` -> `{terminated['current_state']}`)."
                )
                state.add_assistant_message(msg, metadata={"executed_action": "terminate_ec2_instance"})
                return {"status": "success", "message": msg, "result": terminated}

            if action.operation_type == "create_security_group":
                params = action.parameters
                sg = self.ec2_manager.create_security_group(
                    confirmation_manager=cm,
                    group_name=params["group_name"],
                    description=params["description"],
                    vpc_id=params.get("vpc_id") or None,
                    ingress_rules=params.get("ingress_rules") or None,
                    action_id=action.action_id,
                )
                msg = (
                    f"Created Security Group **{sg['group_id']}** (`{sg['group_name']}`) "
                    f"with {len(sg['ingress_rules'])} initial inbound rule(s)."
                )
                state.add_assistant_message(msg, metadata={"executed_action": "create_security_group"})
                return {"status": "success", "message": msg, "result": sg}

            if action.operation_type == "add_security_group_rule":
                params = action.parameters
                rule = self.ec2_manager.add_security_group_rule(
                    confirmation_manager=cm,
                    group_id=params["group_id"],
                    protocol=params["protocol"],
                    from_port=params["from_port"],
                    to_port=params["to_port"],
                    cidr_ip=params["cidr_ip"],
                    description=params.get("description", ""),
                    action_id=action.action_id,
                )
                msg = (
                    f"Added inbound rule to **{rule['group_id']}**: "
                    f"`{rule['protocol'].upper()} {rule['from_port']}-{rule['to_port']}` from `{rule['cidr_ip']}`."
                )
                state.add_assistant_message(msg, metadata={"executed_action": "add_security_group_rule"})
                return {"status": "success", "message": msg, "result": rule}

            if action.operation_type == "create_key_pair":
                params = action.parameters
                kp = self.ec2_manager.create_key_pair(
                    confirmation_manager=cm,
                    key_name=params["key_name"],
                    action_id=action.action_id,
                )
                pem_block = (
                    f"\n\nSave your private key (`.pem`) now—it will not be shown again or logged:\n"
                    f"```pem\n{kp['key_material']}\n```"
                    if kp.get("key_material")
                    else ""
                )
                msg = (
                    f"Created EC2 Key Pair **{kp['key_name']}** "
                    f"(ID: `{kp['key_pair_id']}`, Fingerprint: `{kp['key_fingerprint']}`).{pem_block}"
                )
                state.add_assistant_message(msg, metadata={"executed_action": "create_key_pair"})
                return {"status": "success", "message": msg, "result": kp}

            raise ConfirmationError(f"Unsupported operation type: {action.operation_type}")
        except Exception as exc:
            err_msg = f"Execution failed after confirmation: {exc}"
            state.add_assistant_message(err_msg)
            return {"status": "error", "message": err_msg}

    def cancel_pending_action(self, action_id: Optional[str], state: AgentState) -> Dict[str, Any]:
        """Cancel the currently staged pending operation."""
        cancelled = state.confirmation_manager.cancel(action_id=action_id)
        if cancelled is None:
            return {"status": "noop", "message": "No pending action to cancel."}

        self.activity_logger.log_event(
            operation_type=cancelled.operation_type.upper(),
            status="CANCELLED",
            instance_id=str(cancelled.parameters.get("instance_id", "-")),
            details=f"User cancelled pending action {cancelled.action_id}.",
        )
        msg = f"❎ Cancelled pending operation: {cancelled.summary}"
        state.add_assistant_message(msg)
        return {"status": "cancelled", "message": msg}

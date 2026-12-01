"""Conversation and confirmation state container for CloudBot."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List

from security.confirmation import ConfirmationManager


@dataclass
class AgentState:
    """Holds multi-turn chat history, tool status trace, and pending confirmation state."""

    messages: List[Dict[str, Any]] = field(default_factory=list)
    confirmation_manager: ConfirmationManager = field(default_factory=ConfirmationManager)
    tool_history: List[Dict[str, Any]] = field(default_factory=list)

    def add_user_message(self, content: str) -> None:
        """Append a user message to conversation history."""
        self.messages.append({"role": "user", "content": content})

    def add_assistant_message(self, content: str, metadata: Dict[str, Any] | None = None) -> None:
        """Append an assistant message to conversation history."""
        entry: Dict[str, Any] = {"role": "assistant", "content": content}
        if metadata:
            entry["metadata"] = metadata
        self.messages.append(entry)

    def record_tool_event(self, event: Dict[str, Any]) -> None:
        """Store a tool execution status record for UI visibility."""
        self.tool_history.append(event)

    def conversation_for_llm(self, max_turns: int = 20) -> List[Dict[str, Any]]:
        """Return recent user/assistant messages formatted for the Groq chat API."""
        llm_messages: List[Dict[str, Any]] = []
        for msg in self.messages[-max_turns:]:
            role = msg.get("role")
            content = msg.get("content")
            if role in {"user", "assistant"} and isinstance(content, str) and content.strip():
                llm_messages.append({"role": role, "content": content})
        return llm_messages

    def reset(self) -> None:
        """Clear conversation history and cancel any unexecuted confirmation."""
        self.messages.clear()
        self.tool_history.clear()
        self.confirmation_manager.cancel()

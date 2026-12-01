"""Conversational chat interface component for CloudBot."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Optional

import streamlit as st

from agent.agent_state import AgentState
from agent.cloud_agent import CloudAgent
from ui.components import render_tool_status_pills
from ui.confirmation_ui import render_confirmation_panel

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
ASSISTANT_AVATAR = str(ASSETS_DIR / "assistant_avatar.svg")
USER_AVATAR = str(ASSETS_DIR / "user_avatar.svg")
_BR_TAG_RE = re.compile(r"\s*<br\s*/?>\s*", flags=re.IGNORECASE)


def _clean_markdown_breaks(text: str) -> str:
    """Convert raw HTML <br> tags into valid Markdown breaks across prose and tables."""
    if not text or "<br" not in text.lower():
        return text

    cleaned_lines = []
    for line in text.splitlines():
        if line.lstrip().startswith("|"):
            def _table_repl(match: re.Match[str]) -> str:
                after = line[match.end() :]
                return " " if after.lstrip().startswith(("•", "-", "*")) else "; "

            cleaned_lines.append(_BR_TAG_RE.sub(_table_repl, line).strip())
        else:
            cleaned_lines.append(_BR_TAG_RE.sub("  \n", line))
    return "\n".join(cleaned_lines)


def _avatar_for_role(role: str) -> str:
    """Return the custom SVG avatar asset path corresponding to a chat role."""
    if role.lower() in {"user", "human"}:
        return USER_AVATAR
    return ASSISTANT_AVATAR


def render_chat_interface(
    agent: CloudAgent,
    state: AgentState,
    queued_prompt: Optional[str] = None,
) -> None:
    """Render chat transcript, tool status badges, confirmation panel, and chat input."""
    if not state.messages:
        st.markdown(
            """
            <div class="cb-welcome-grid">
                <div class="cb-welcome-card">
                    <h4>EC2 Lifecycle Operations</h4>
                    <p>List running instances, inspect details by ID or Name, or stage guarded single-instance launches and terminations.</p>
                </div>
                <div class="cb-welcome-card">
                    <h4>AWS Architecture &amp; RAG</h4>
                    <p>Ask about EC2 sizing (e.g. Flask apps), AMIs, EBS volumes, security groups, pricing models, and best practices.</p>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    for message in state.messages:
        role = message.get("role", "assistant")
        with st.chat_message(role, avatar=_avatar_for_role(role)):
            st.markdown(_clean_markdown_breaks(message.get("content", "")))
            metadata = message.get("metadata") or {}
            if role == "assistant" and metadata.get("tool_events"):
                render_tool_status_pills(metadata["tool_events"])

    # Show active confirmation panel directly below the latest chat messages (no scroll up)
    action_outcome = render_confirmation_panel(agent, state)
    if action_outcome in {"success", "cancelled"}:
        st.session_state.pop("ec2_dashboard_data", None)
        st.session_state.pop("ec2_network_storage_data", None)
        st.rerun()

    user_prompt = queued_prompt or st.chat_input(
        "Ask about AWS EC2 or instruct CloudBot (e.g., 'Show me all running instances')..."
    )
    if user_prompt:
        with st.chat_message("user", avatar=USER_AVATAR):
            st.markdown(user_prompt)

        with st.spinner("CloudBot is analyzing your request and running validated tools..."):
            result = agent.process_message(user_prompt, state)

        if result.get("tool_events"):
            st.session_state.pop("ec2_dashboard_data", None)
            st.session_state.pop("ec2_network_storage_data", None)

        st.rerun()

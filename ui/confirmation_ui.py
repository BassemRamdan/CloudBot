"""Human-in-the-loop confirmation UI component."""

from __future__ import annotations

import html
from typing import Optional

import streamlit as st
import streamlit.components.v1 as components

from agent.agent_state import AgentState
from agent.cloud_agent import CloudAgent
from security.confirmation import PendingAction


def render_confirmation_panel(agent: CloudAgent, state: AgentState) -> Optional[str]:
    """Display pending operation details with Confirm and Cancel buttons."""
    action: Optional[PendingAction] = state.confirmation_manager.active_action
    if action is None or action.status != "pending":
        return None

    with st.container(border=True):
        st.markdown(
            f"""
            <div id="cb-confirm-anchor"></div>
            <div class="cb-confirm-banner">
                <div class="cb-confirm-title">Human Confirmation Required</div>
                <div class="cb-confirm-meta">
                    Action ID: <code>{html.escape(action.action_id)}</code> &nbsp;|&nbsp;
                    Created: <code>{html.escape(action.created_at)}</code>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(f"**Pending Operation:** {action.summary}")

        rows_html = []
        for key, value in action.display_details.items():
            formatted_val = (
                ", ".join(f"{k}={v}" for k, v in value.items())
                if isinstance(value, dict)
                else str(value)
            )
            rows_html.append(
                f"<tr>"
                f"<td style='padding:0.42rem 0.7rem;border-bottom:1px solid #E6D9C7;font-weight:600;color:#5C4433;width:30%;vertical-align:top;'>{html.escape(str(key))}</td>"
                f"<td style='padding:0.42rem 0.7rem;border-bottom:1px solid #E6D9C7;color:#241912;font-family:JetBrains Mono,Consolas,monospace;font-size:0.82rem;white-space:pre-wrap;word-break:break-word;'>{html.escape(formatted_val)}</td>"
                f"</tr>"
            )
        st.markdown(
            f"<table style='width:100%;border-collapse:collapse;background:#FFFFFF;border:1px solid #D5C3AA;border-radius:8px;overflow:hidden;margin:0.4rem 0 0.75rem 0;'>"
            f"<thead><tr style='background:#EFE5D4;'>"
            f"<th style='text-align:left;padding:0.45rem 0.7rem;border-bottom:1px solid #D5C3AA;font-size:0.78rem;color:#4A2E1B;'>Parameter</th>"
            f"<th style='text-align:left;padding:0.45rem 0.7rem;border-bottom:1px solid #D5C3AA;font-size:0.78rem;color:#4A2E1B;'>Value</th>"
            f"</tr></thead>"
            f"<tbody>{''.join(rows_html)}</tbody>"
            f"</table>",
            unsafe_allow_html=True,
        )

        col_confirm, col_cancel, _ = st.columns([1.2, 1, 2.8])
        with col_confirm:
            confirm_clicked = st.button(
                "Confirm & Execute",
                key=f"confirm_{action.action_id}",
                type="primary",
                use_container_width=True,
            )
        with col_cancel:
            cancel_clicked = st.button(
                "Cancel",
                key=f"cancel_{action.action_id}",
                use_container_width=True,
            )

    if confirm_clicked:
        result = agent.execute_confirmed_action(action.action_id, state)
        if result["status"] == "success":
            st.success(result["message"])
        else:
            st.error(result["message"])
        return result["status"]

    if cancel_clicked:
        result = agent.cancel_pending_action(action.action_id, state)
        st.info(result["message"])
        return "cancelled"

    if st.session_state.get("last_scrolled_action_id") != action.action_id:
        st.session_state["last_scrolled_action_id"] = action.action_id
        components.html(
            """
            <script>
                const anchor = window.parent.document.getElementById("cb-confirm-anchor");
                if (anchor) {
                    anchor.scrollIntoView({ behavior: "smooth", block: "center" });
                }
            </script>
            """,
            height=0,
        )

    return None

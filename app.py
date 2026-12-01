"""Main Streamlit entry point for CloudBot — Intelligent AI Agent for EC2 Automation."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from agent.agent_state import AgentState
from agent.cloud_agent import CloudAgent
from aws.aws_client import AWSClientFactory
from aws.ec2_manager import EC2Manager
from config.settings import get_settings
from rag.retriever import AWSKnowledgeRetriever
from ui.chat_interface import render_chat_interface
from ui.components import inject_light_theme, render_sidebar, render_top_header
from ui.dashboard import render_activity_logs, render_ec2_dashboard
from utils.logger import ActivityLogger


def _init_session_services() -> None:
    """Initialize stateful services once per Streamlit user session."""
    settings = get_settings()
    if "agent_state" not in st.session_state:
        st.session_state["agent_state"] = AgentState()

    if "activity_logger" not in st.session_state:
        st.session_state["activity_logger"] = ActivityLogger()

    if "retriever" not in st.session_state:
        retriever = AWSKnowledgeRetriever(settings=settings)
        retriever.ensure_indexed()
        st.session_state["retriever"] = retriever

    if "ec2_manager" not in st.session_state:
        st.session_state["ec2_manager"] = EC2Manager(
            settings=settings,
            activity_logger=st.session_state["activity_logger"],
        )

    if "cloud_agent" not in st.session_state:
        st.session_state["cloud_agent"] = CloudAgent(
            ec2_manager=st.session_state["ec2_manager"],
            retriever=st.session_state["retriever"],
            activity_logger=st.session_state["activity_logger"],
        )


def main() -> None:
    """Render the CloudBot Streamlit application."""
    st.set_page_config(
        page_title="CloudBot — EC2 Automation Agent",
        page_icon=str(Path(__file__).resolve().parent / "assets" / "assistant_avatar.svg"),
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_light_theme()
    _init_session_services()

    settings = get_settings()
    state: AgentState = st.session_state["agent_state"]
    agent: CloudAgent = st.session_state["cloud_agent"]
    ec2_manager: EC2Manager = st.session_state["ec2_manager"]
    retriever: AWSKnowledgeRetriever = st.session_state["retriever"]
    activity_logger: ActivityLogger = st.session_state["activity_logger"]

    sidebar_actions = render_sidebar(
        settings=settings,
        aws_status=st.session_state.get("aws_connection_status"),
        kb_chunk_count=retriever.vector_store.count(),
    )

    if sidebar_actions["test_aws"]:
        factory = AWSClientFactory(settings)
        st.session_state["aws_connection_status"] = factory.test_connection()
        st.rerun()

    if sidebar_actions["reindex_kb"]:
        count = retriever.ensure_indexed(force_reindex=True)
        st.toast(f"Re-indexed {count} AWS documentation chunks into ChromaDB.")
        st.rerun()

    if sidebar_actions["clear_chat"]:
        state.reset()
        st.rerun()

    render_top_header(settings)

    tab_chat, tab_dashboard, tab_logs = st.tabs(
        ["Chat Assistant", "EC2 Dashboard", "Activity Logs"]
    )

    with tab_chat:
        render_chat_interface(
            agent=agent,
            state=state,
            queued_prompt=sidebar_actions.get("quick_prompt"),
        )

    with tab_dashboard:
        render_ec2_dashboard(ec2_manager)

    with tab_logs:
        render_activity_logs(activity_logger)


if __name__ == "__main__":
    main()

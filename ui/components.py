"""Shared light-theme CSS, status badges, header, and sidebar components for Streamlit."""

from __future__ import annotations

import html
from typing import Any, Dict, List

import streamlit as st

from config.settings import Settings

LIGHT_THEME_CSS = """
<style>
    /* Rich 3-Color Palette: Espresso Brown (#4A2E1B), Warm Sand (#EDE3D2 / #F6EFE4), Forest Teal (#1F5E53) */
    @keyframes cbFadeSlideUp {
        from {
            opacity: 0;
            transform: translateY(8px);
        }
        to {
            opacity: 1;
            transform: translateY(0);
        }
    }
    @keyframes cbFadeIn {
        from { opacity: 0; }
        to { opacity: 1; }
    }
    @keyframes cbPulseDot {
        0%, 100% {
            transform: scale(1);
            box-shadow: 0 0 0 0 rgba(121, 194, 180, 0.65);
        }
        50% {
            transform: scale(1.12);
            box-shadow: 0 0 0 5px rgba(121, 194, 180, 0);
        }
    }

    html, body, [class*="css"] {
        font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }
    .stApp {
        background-color: #E7DAC5;
        background-image:
            radial-gradient(circle, rgba(92, 58, 33, 0.15) 1.25px, transparent 1.25px),
            radial-gradient(880px circle at 14% 10%, rgba(145, 92, 52, 0.18), transparent 60%),
            radial-gradient(820px circle at 88% 86%, rgba(31, 94, 83, 0.16), transparent 60%),
            linear-gradient(155deg, #F0E7D8 0%, #E6D9C4 50%, #DFD0B7 100%);
        background-size: 24px 24px, 100% 100%, 100% 100%, 100% 100%;
        background-attachment: fixed;
        color: #241912;
    }
    [data-testid="stAppViewContainer"],
    [data-testid="stMain"] {
        background: transparent !important;
    }
    header[data-testid="stHeader"] {
        background-color: rgba(240, 231, 216, 0.82);
        backdrop-filter: blur(10px);
        border-bottom: 1px solid rgba(181, 157, 127, 0.55);
    }
    .main .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2.5rem;
        max-width: 1180px;
    }

    /* Custom Warm Scrollbar */
    ::-webkit-scrollbar {
        width: 8px;
        height: 8px;
    }
    ::-webkit-scrollbar-track {
        background: #E8DEC9;
    }
    ::-webkit-scrollbar-thumb {
        background: #C4AE91;
        border-radius: 999px;
    }
    ::-webkit-scrollbar-thumb:hover {
        background: #9E8363;
    }

    /* Sidebar Surface & Distinct Layered Background */
    section[data-testid="stSidebar"] {
        background-color: #EFE5D4;
        background-image:
            repeating-linear-gradient(
                135deg,
                rgba(92, 58, 33, 0.045) 0px,
                rgba(92, 58, 33, 0.045) 1px,
                transparent 1px,
                transparent 14px
            ),
            radial-gradient(360px circle at 18% 4%, rgba(92, 58, 33, 0.16), transparent 65%),
            radial-gradient(340px circle at 92% 96%, rgba(31, 94, 83, 0.14), transparent 65%),
            linear-gradient(180deg, #F6EFE3 0%, #ECE0CC 55%, #E4D4BA 100%);
        border-right: 1px solid #CBB597;
        box-shadow: 2px 0 14px rgba(58, 34, 19, 0.06);
    }
    section[data-testid="stSidebar"] > div:first-child {
        padding-top: 1.25rem;
    }

    /* Brand Header */
    .cb-brand {
        display: flex;
        align-items: center;
        gap: 0.7rem;
        margin-bottom: 0.35rem;
        animation: cbFadeIn 0.35s ease-out both;
    }
    .cb-brand-mark {
        width: 38px;
        height: 38px;
        border-radius: 10px;
        background: linear-gradient(135deg, #4A2E1B 0%, #7A4B2A 100%);
        color: #FAF5EC;
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: 700;
        font-size: 0.95rem;
        letter-spacing: -0.02em;
        box-shadow: 0 2px 8px rgba(74, 46, 27, 0.28);
        flex-shrink: 0;
        transition: transform 0.22s cubic-bezier(0.16, 1, 0.3, 1), box-shadow 0.22s ease;
    }
    .cb-brand:hover .cb-brand-mark {
        transform: translateY(-1px) scale(1.04);
        box-shadow: 0 4px 12px rgba(74, 46, 27, 0.36);
    }
    .cb-brand-title {
        font-size: 1.25rem;
        font-weight: 700;
        color: #241912;
        line-height: 1.15;
        margin: 0;
    }
    .cb-brand-sub {
        font-size: 0.78rem;
        color: #6B5342;
        margin: 0;
    }

    /* Top App Header Bar (Rich Espresso Brown Banner) */
    .cb-topbar {
        background: linear-gradient(135deg, #4A2E1B 0%, #684127 100%);
        border: 1px solid #3D2414;
        border-radius: 14px;
        padding: 1.05rem 1.35rem;
        margin-bottom: 1.15rem;
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 0.75rem;
        box-shadow: 0 4px 16px rgba(74, 46, 27, 0.18);
        animation: cbFadeSlideUp 0.35s cubic-bezier(0.16, 1, 0.3, 1) both;
    }
    .cb-topbar-title {
        font-size: 1.2rem;
        font-weight: 700;
        color: #FAF5EC;
        letter-spacing: -0.015em;
    }
    .cb-topbar-sub {
        font-size: 0.82rem;
        color: #E6D7C3;
        margin-top: 0.15rem;
    }
    .cb-topbar-badges {
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: 0.45rem;
    }
    .cb-chip {
        display: inline-flex;
        align-items: center;
        gap: 0.4rem;
        padding: 0.28rem 0.72rem;
        border-radius: 999px;
        font-size: 0.76rem;
        font-weight: 600;
        background-color: #F6EFE4;
        border: 1px solid #D5C3AA;
        color: #4A2E1B;
        transition: transform 0.18s cubic-bezier(0.16, 1, 0.3, 1), box-shadow 0.18s ease;
    }
    .cb-chip:hover {
        transform: translateY(-1px);
        box-shadow: 0 3px 8px rgba(24, 14, 8, 0.22);
    }
    .cb-chip-blue {
        background-color: #1F5E53;
        border-color: #2D7A6C;
        color: #FAF5EC;
    }
    .cb-chip-green {
        background-color: #3A2213;
        border-color: #855838;
        color: #F6EFE4;
    }
    .cb-live-dot {
        width: 7px;
        height: 7px;
        border-radius: 9999px;
        background-color: #79C2B4;
        display: inline-block;
        animation: cbPulseDot 2.4s ease-in-out infinite;
    }

    /* Sidebar Environment Key-Value Card */
    .cb-section-label {
        font-size: 0.72rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #6B5342;
        margin: 0.6rem 0 0.5rem 0;
    }
    .cb-kv-card {
        background-color: #FAF5EC;
        border: 1px solid #D5C3AA;
        border-radius: 10px;
        padding: 0.55rem 0.75rem;
        margin-bottom: 0.75rem;
        box-shadow: 0 1px 3px rgba(74, 46, 27, 0.05);
        animation: cbFadeIn 0.35s ease-out both;
    }
    .cb-kv-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 0.5rem;
        padding: 0.34rem 0.25rem;
        border-bottom: 1px solid #E6D9C7;
        border-radius: 6px;
        font-size: 0.8rem;
        transition: background-color 0.15s ease;
    }
    .cb-kv-row:hover {
        background-color: #F2E9DA;
    }
    .cb-kv-row:last-child {
        border-bottom: none;
    }
    .cb-kv-key {
        color: #5C4433;
        font-weight: 600;
        white-space: nowrap;
    }
    .cb-kv-val {
        color: #241912;
        font-family: "JetBrains Mono", Consolas, monospace;
        font-size: 0.75rem;
        background-color: #EDE3D2;
        border: 1px solid #D5C3AA;
        border-radius: 6px;
        padding: 0.1rem 0.45rem;
        max-width: 155px;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
    }
    .cb-status-ok {
        color: #FAF5EC;
        background-color: #1F5E53;
        border-color: #1F5E53;
        font-family: inherit;
        font-weight: 600;
    }
    .cb-status-err {
        color: #FAF5EC;
        background-color: #9F2B1D;
        border-color: #9F2B1D;
        font-family: inherit;
        font-weight: 600;
    }

    /* Native Buttons */
    .stButton > button {
        border-radius: 8px;
        font-weight: 600;
        font-size: 0.84rem;
        border: 1px solid #C8B397;
        background-color: #FAF5EC;
        color: #3D2516;
        transition: transform 0.16s cubic-bezier(0.16, 1, 0.3, 1), background-color 0.18s ease, border-color 0.18s ease, color 0.18s ease, box-shadow 0.18s ease;
        box-shadow: 0 1px 2px rgba(36, 25, 18, 0.05);
    }
    .stButton > button:hover {
        border-color: #5C3A21;
        color: #FAF5EC;
        background-color: #5C3A21;
        transform: translateY(-1px);
        box-shadow: 0 4px 10px rgba(74, 46, 27, 0.16);
    }
    .stButton > button:active {
        transform: translateY(0) scale(0.985);
    }
    .stButton > button[kind="primary"] {
        background-color: #5C3A21;
        border-color: #4A2E1B;
        color: #FAF5EC;
    }
    .stButton > button[kind="primary"]:hover {
        background-color: #432816;
        border-color: #351E10;
        color: #FAF5EC;
        box-shadow: 0 4px 12px rgba(74, 46, 27, 0.24);
    }

    /* Sidebar Quick Prompt Buttons */
    section[data-testid="stSidebar"] .stButton > button {
        text-align: left;
        justify-content: flex-start;
        font-weight: 500;
        font-size: 0.81rem;
        padding: 0.48rem 0.72rem;
    }
    section[data-testid="stSidebar"] .stButton > button:hover {
        transform: translateX(3px);
    }

    /* Tabs */
    .stTabs [data-baseweb="tab-list"] {
        gap: 0.4rem;
        background-color: #F6EFE4;
        padding: 0.35rem;
        border-radius: 10px;
        border: 1px solid #D5C3AA;
        margin-bottom: 0.85rem;
    }
    .stTabs [data-baseweb="tab"] {
        border-radius: 7px;
        padding: 0.45rem 0.95rem;
        font-weight: 600;
        font-size: 0.86rem;
        color: #5C4433;
        border: none;
        transition: background-color 0.18s ease, color 0.18s ease, transform 0.15s ease;
    }
    .stTabs [data-baseweb="tab"]:hover {
        background-color: #EDE3D2;
        color: #4A2E1B;
    }
    .stTabs [aria-selected="true"] {
        background-color: #5C3A21 !important;
        color: #FAF5EC !important;
        box-shadow: 0 2px 6px rgba(74, 46, 27, 0.18);
    }
    .stTabs [data-baseweb="tab-highlight"] {
        display: none;
    }

    /* Metric Cards */
    [data-testid="stMetric"] {
        background-color: #FAF5EC;
        border: 1px solid #D5C3AA;
        border-left: 5px solid #1F5E53;
        border-radius: 12px;
        padding: 0.95rem 1.15rem;
        box-shadow: 0 2px 5px rgba(74, 46, 27, 0.06);
        animation: cbFadeSlideUp 0.35s cubic-bezier(0.16, 1, 0.3, 1) both;
        transition: transform 0.2s cubic-bezier(0.16, 1, 0.3, 1), box-shadow 0.2s ease, border-color 0.2s ease;
    }
    [data-testid="stMetric"]:hover {
        transform: translateY(-2px);
        box-shadow: 0 8px 18px rgba(74, 46, 27, 0.1);
        border-color: #C2AB8C;
    }
    [data-testid="stMetricLabel"] {
        font-size: 0.8rem;
        font-weight: 600;
        color: #6B5342;
    }
    [data-testid="stMetricValue"] {
        font-size: 1.75rem;
        font-weight: 700;
        color: #241912;
        font-variant-numeric: tabular-nums;
    }

    /* Chat Messages, Custom Circular Avatars & Input */
    [data-testid="stChatMessage"] {
        background-color: #FAF5EC;
        border: 1px solid #D5C3AA;
        border-radius: 12px;
        padding: 1rem 1.2rem;
        margin-bottom: 0.75rem;
        gap: 0.9rem;
        align-items: flex-start;
        box-shadow: 0 1px 3px rgba(36, 25, 18, 0.04);
        animation: cbFadeSlideUp 0.32s cubic-bezier(0.16, 1, 0.3, 1) both;
        transition: border-color 0.2s ease, box-shadow 0.2s ease, transform 0.2s cubic-bezier(0.16, 1, 0.3, 1);
    }
    [data-testid="stChatMessage"]:hover {
        border-color: #BFA889;
        box-shadow: 0 4px 14px rgba(74, 46, 27, 0.08);
    }
    [data-testid="stChatMessage"]:has([aria-label="Chat message from user"]) {
        background-color: #F2E9DA;
        border-color: #CCB79B;
    }
    [data-testid="stChatMessage"] > img,
    [data-testid="stChatMessageAvatarCustom"],
    [data-testid="stChatMessageAvatarUser"],
    [data-testid="stChatMessageAvatarAssistant"] {
        width: 36px !important;
        height: 36px !important;
        min-width: 36px !important;
        min-height: 36px !important;
        border-radius: 9999px !important;
        overflow: hidden !important;
        padding: 0 !important;
        margin-top: 0.1rem;
        background-color: transparent !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        box-shadow: 0 1px 4px rgba(36, 25, 18, 0.12);
        transition: transform 0.22s cubic-bezier(0.16, 1, 0.3, 1), box-shadow 0.22s ease;
    }
    [data-testid="stChatMessage"]:hover > img,
    [data-testid="stChatMessage"]:hover [data-testid="stChatMessageAvatarCustom"] {
        transform: scale(1.06);
        box-shadow: 0 0 0 3px rgba(92, 58, 33, 0.16);
    }
    [data-testid="stChatMessageAvatarCustom"] img,
    [data-testid="stChatMessageAvatarUser"] img,
    [data-testid="stChatMessageAvatarAssistant"] img {
        width: 36px !important;
        height: 36px !important;
        border-radius: 9999px !important;
        object-fit: cover !important;
        display: block !important;
    }
    [data-testid="stChatMessageContent"] {
        font-size: 0.94rem;
        line-height: 1.62;
        color: #241912;
        padding-top: 0.1rem;
    }
    [data-testid="stChatMessageContent"] p:last-child {
        margin-bottom: 0;
    }
    [data-testid="stChatMessageContent"] code {
        background-color: #EAE0CF;
        color: #4A2E1B;
        border: 1px solid #D8C7AE;
        border-radius: 5px;
        padding: 0.08rem 0.35rem;
        font-size: 0.84em;
    }
    [data-testid="stChatInput"] {
        width: 100% !important;
        max-width: 100% !important;
        box-sizing: border-box !important;
        background-color: #FFFDF9 !important;
        border: 1px solid #C8B397 !important;
        border-radius: 16px !important;
        overflow: hidden !important;
        margin-top: 0.35rem;
        box-shadow: 0 3px 12px rgba(74, 46, 27, 0.08);
        transition: border-color 0.2s ease, box-shadow 0.2s ease;
    }
    [data-testid="stChatInput"] > div {
        background-color: transparent !important;
        border: none !important;
        box-shadow: none !important;
        width: 100% !important;
        box-sizing: border-box !important;
    }
    [data-testid="stChatInput"] > div > div {
        background-color: transparent !important;
        border: none !important;
        box-shadow: none !important;
        display: flex !important;
        align-items: center !important;
        gap: 0.5rem !important;
        padding: 0.5rem 0.6rem 0.5rem 0.95rem !important;
        width: 100% !important;
        box-sizing: border-box !important;
    }
    [data-testid="stChatInput"] [data-baseweb="textarea"],
    [data-testid="stChatInput"] [data-baseweb="base-input"] {
        background-color: transparent !important;
        border: none !important;
        box-shadow: none !important;
        padding: 0 !important;
        width: 100% !important;
        box-sizing: border-box !important;
    }
    [data-testid="stChatInputTextArea"] {
        background-color: transparent !important;
        color: #241912 !important;
        font-size: 0.94rem !important;
        line-height: 1.5 !important;
        padding: 0.25rem 0 !important;
    }
    [data-testid="stChatInputTextArea"]::placeholder {
        color: #7A6351 !important;
    }
    [data-testid="stChatInputSubmitButton"] {
        width: 36px !important;
        height: 36px !important;
        min-width: 36px !important;
        min-height: 36px !important;
        border-radius: 9999px !important;
        background-color: #EFE5D4 !important;
        color: #7A6351 !important;
        display: inline-flex !important;
        align-items: center !important;
        justify-content: center !important;
        flex-shrink: 0 !important;
        margin: 0 !important;
        transition: background-color 0.18s ease, transform 0.16s ease, color 0.18s ease;
    }
    [data-testid="stChatInputSubmitButton"]:not(:disabled) {
        background-color: #5C3A21 !important;
        color: #FAF5EC !important;
        box-shadow: 0 2px 6px rgba(74, 46, 27, 0.22);
    }
    [data-testid="stChatInputSubmitButton"]:not(:disabled):hover {
        background-color: #432816 !important;
        transform: scale(1.05);
    }
    [data-testid="stChatInput"]:focus-within {
        border-color: #5C3A21 !important;
        box-shadow: 0 0 0 3px rgba(92, 58, 33, 0.16), 0 6px 16px rgba(74, 46, 27, 0.1);
    }

    /* Bordered Containers (Confirmation & Onboarding Cards) */
    [data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #FAF5EC;
        border-color: #D5C3AA !important;
        border-radius: 12px !important;
        box-shadow: 0 2px 8px rgba(74, 46, 27, 0.07);
        animation: cbFadeSlideUp 0.32s cubic-bezier(0.16, 1, 0.3, 1) both;
    }
    .cb-confirm-banner {
        background-color: #F4E4CE;
        border: 1px solid #D9B68C;
        border-left: 5px solid #5C3A21;
        border-radius: 8px;
        padding: 0.7rem 0.95rem;
        margin-bottom: 0.6rem;
    }
    .cb-confirm-title {
        font-size: 0.92rem;
        font-weight: 700;
        color: #4A2E1B;
        margin: 0;
    }
    .cb-confirm-meta {
        font-size: 0.78rem;
        color: #6B4429;
        margin-top: 0.15rem;
    }

    /* Onboarding Welcome Cards */
    .cb-welcome-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
        gap: 0.9rem;
        margin: 0.5rem 0 1rem 0;
    }
    .cb-welcome-card {
        background-color: #FAF5EC;
        border: 1px solid #D5C3AA;
        border-top: 4px solid #1F5E53;
        border-radius: 12px;
        padding: 1.05rem 1.15rem;
        box-shadow: 0 2px 6px rgba(74, 46, 27, 0.05);
        animation: cbFadeSlideUp 0.36s cubic-bezier(0.16, 1, 0.3, 1) both;
        transition: transform 0.22s cubic-bezier(0.16, 1, 0.3, 1), box-shadow 0.22s ease, border-color 0.22s ease;
    }
    .cb-welcome-card:first-child {
        border-top-color: #5C3A21;
    }
    .cb-welcome-card:nth-child(2) {
        animation-delay: 0.07s;
    }
    .cb-welcome-card:hover {
        transform: translateY(-3px);
        box-shadow: 0 8px 20px rgba(74, 46, 27, 0.1);
        border-color: #BFA889;
    }
    .cb-welcome-card h4 {
        font-size: 0.94rem;
        font-weight: 700;
        color: #241912;
        margin: 0 0 0.4rem 0;
    }
    .cb-welcome-card p {
        font-size: 0.82rem;
        color: #5C4433;
        margin: 0;
        line-height: 1.45;
    }

    /* DataFrames & Tables */
    [data-testid="stDataFrame"], [data-testid="stTable"] {
        border: 1px solid #D5C3AA;
        border-radius: 10px;
        overflow: hidden;
        background-color: #FAF5EC;
        animation: cbFadeIn 0.3s ease-out both;
    }

    /* Tool Execution Status Pills */
    .cb-pill-row {
        margin-top: 0.5rem;
        display: flex;
        flex-wrap: wrap;
        gap: 0.35rem;
    }
    .cb-pill {
        display: inline-flex;
        align-items: center;
        padding: 0.2rem 0.65rem;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 600;
        border: 1px solid #D5C3AA;
        background-color: #EDE3D2;
        color: #4A2E1B;
        font-family: "JetBrains Mono", Consolas, monospace;
        transition: transform 0.16s ease, box-shadow 0.16s ease;
    }
    .cb-pill:hover {
        transform: translateY(-1px);
        box-shadow: 0 2px 6px rgba(36, 25, 18, 0.12);
    }
    .cb-pill-ok {
        background-color: #1F5E53;
        border-color: #1F5E53;
        color: #FAF5EC;
    }
    .cb-pill-warn {
        background-color: #8C4F24;
        border-color: #8C4F24;
        color: #FAF5EC;
    }
    .cb-pill-err {
        background-color: #9F2B1D;
        border-color: #9F2B1D;
        color: #FAF5EC;
    }

    @media (prefers-reduced-motion: reduce) {
        *, *::before, *::after {
            animation-duration: 0.01ms !important;
            animation-iteration-count: 1 !important;
            transition-duration: 0.01ms !important;
        }
    }
</style>
"""


def inject_light_theme() -> None:
    """Apply clean, light-theme CSS styles to the Streamlit page."""
    st.markdown(LIGHT_THEME_CSS, unsafe_allow_html=True)


def render_top_header(settings: Settings) -> None:
    """Render a compact, high-clarity application header strip."""
    model_escaped = html.escape(settings.groq_model)
    region_escaped = html.escape(settings.aws_region)
    types_escaped = html.escape(", ".join(settings.allowed_instance_types))
    st.markdown(
        f"""
        <div class="cb-topbar">
            <div>
                <div class="cb-topbar-title">CloudBot EC2 Automation Console</div>
                <div class="cb-topbar-sub">
                    Validated Boto3 operations, human-in-the-loop approval, and AWS documentation RAG
                </div>
            </div>
            <div class="cb-topbar-badges">
                <span class="cb-chip cb-chip-blue"><span class="cb-live-dot"></span>Region: {region_escaped}</span>
                <span class="cb-chip">Model: {model_escaped}</span>
                <span class="cb-chip cb-chip-green">Guardrails: {types_escaped} (max 1)</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_tool_status_pills(tool_events: List[Dict[str, Any]]) -> None:
    """Render concise tool execution status pills below an assistant message."""
    if not tool_events:
        return

    pills_html = []
    for event in tool_events:
        tool_name = html.escape(str(event.get("tool", "tool")))
        status = html.escape(str(event.get("status", "unknown")))
        cls = "cb-pill"
        if status == "success":
            cls += " cb-pill-ok"
        elif status == "confirmation_required":
            cls += " cb-pill-warn"
        elif status in {"policy_blocked", "aws_error", "error"}:
            cls += " cb-pill-err"
        pills_html.append(f'<span class="{cls}">{tool_name} · {status}</span>')

    st.markdown(f'<div class="cb-pill-row">{"".join(pills_html)}</div>', unsafe_allow_html=True)


def render_sidebar(
    settings: Settings,
    aws_status: Dict[str, Any] | None,
    kb_chunk_count: int,
) -> Dict[str, Any]:
    """Render sidebar configuration summary, connection checks, and quick prompts."""
    actions: Dict[str, Any] = {
        "test_aws": False,
        "reindex_kb": False,
        "clear_chat": False,
        "quick_prompt": None,
    }

    with st.sidebar:
        st.markdown(
            """
            <div class="cb-brand">
                <div class="cb-brand-mark" aria-hidden="true">
                    <svg viewBox="0 0 28 28" width="22" height="22" fill="none" xmlns="http://www.w3.org/2000/svg">
                        <path
                            d="M8.5 19.2H19.4C21.388 19.2 23 17.588 23 15.6C23 13.784 21.656 12.282 19.908 12.03C19.398 9.366 17.062 7.36 14.24 7.36C11.112 7.36 8.576 9.896 8.576 13.024C8.576 13.204 8.585 13.382 8.602 13.558C6.846 13.895 5.52 15.438 5.52 17.292C5.52 18.346 6.374 19.2 7.428 19.2H8.5Z"
                            stroke="#FAF5EC"
                            stroke-width="1.75"
                            stroke-linecap="round"
                            stroke-linejoin="round"
                        />
                        <path
                            d="M14.24 10.95L15.04 13.23L17.32 14.03L15.04 14.83L14.24 17.11L13.44 14.83L11.16 14.03L13.44 13.23L14.24 10.95Z"
                            fill="#79C2B4"
                        />
                    </svg>
                </div>
                <div>
                    <div class="cb-brand-title">CloudBot</div>
                    <div class="cb-brand-sub">AWS EC2 Automation Agent</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown('<div class="cb-section-label">Environment Status</div>', unsafe_allow_html=True)

        ami_display = settings.ami_id or "Not set"
        if len(ami_display) > 22:
            ami_display = ami_display[:19] + "..."

        groq_badge = (
            '<span class="cb-kv-val cb-status-ok">Configured</span>'
            if settings.has_groq_key()
            else '<span class="cb-kv-val cb-status-err">Missing</span>'
        )
        aws_badge = (
            '<span class="cb-kv-val cb-status-ok">Configured</span>'
            if settings.has_aws_credentials()
            else '<span class="cb-kv-val cb-status-err">Missing</span>'
        )

        st.markdown(
            f"""
            <div class="cb-kv-card">
                <div class="cb-kv-row">
                    <span class="cb-kv-key">Groq Model</span>
                    <span class="cb-kv-val" title="{html.escape(settings.groq_model)}">{html.escape(settings.groq_model)}</span>
                </div>
                <div class="cb-kv-row">
                    <span class="cb-kv-key">Groq API Key</span>
                    {groq_badge}
                </div>
                <div class="cb-kv-row">
                    <span class="cb-kv-key">AWS Region</span>
                    <span class="cb-kv-val">{html.escape(settings.aws_region)}</span>
                </div>
                <div class="cb-kv-row">
                    <span class="cb-kv-key">AWS Creds</span>
                    {aws_badge}
                </div>
                <div class="cb-kv-row">
                    <span class="cb-kv-key">AMI ID</span>
                    <span class="cb-kv-val" title="{html.escape(settings.ami_id or 'Not set')}">{html.escape(ami_display)}</span>
                </div>
                <div class="cb-kv-row">
                    <span class="cb-kv-key">RAG Chunks</span>
                    <span class="cb-kv-val">{kb_chunk_count}</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if settings.ami_id and not settings.ami_id.startswith("ami-"):
            st.warning("AMI_ID in .env does not look like a valid `ami-...` ID. Check your .env formatting.")

        col1, col2 = st.columns(2)
        with col1:
            if st.button("Test AWS", use_container_width=True):
                actions["test_aws"] = True
        with col2:
            if st.button("Rebuild RAG", use_container_width=True):
                actions["reindex_kb"] = True

        if aws_status is not None:
            if aws_status.get("connected") and aws_status.get("ec2_accessible"):
                st.success(aws_status.get("message", "AWS connected."))
            elif aws_status.get("connected"):
                st.warning(aws_status.get("message", "STS valid; EC2 access restricted."))
            else:
                st.error(aws_status.get("message", "AWS connection failed."))

        st.markdown('<div class="cb-section-label">Sample Requests</div>', unsafe_allow_html=True)
        sample_prompts = [
            "Show me all running instances.",
            "Show me all security groups.",
            "Create a security group for a Flask web app on port 5000.",
            "Create a small EC2 instance with an Nginx user data script.",
            "Explain how EC2 security groups work.",
        ]
        for idx, prompt in enumerate(sample_prompts):
            if st.button(prompt, key=f"quick_prompt_{idx}", use_container_width=True):
                actions["quick_prompt"] = prompt

        st.divider()
        if st.button("Clear Conversation", use_container_width=True):
            actions["clear_chat"] = True

    return actions

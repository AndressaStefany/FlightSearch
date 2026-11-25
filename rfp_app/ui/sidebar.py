"""Sidebar: process switcher, RFP settings, LLM switch and legend."""

from __future__ import annotations

import streamlit as st

from .. import config
from ..llm import LLMClient, OfflineClient, gemini_configured
from .state import (
    STAGE_LABELS,
    Stage,
    editor_key,
    gemini_client,
    is_active,
    new_process,
    open_processes,
    switch_process,
)

LEGEND = (
    "**Legend**  \n🤖 AI agent step  \n🧑‍💼 **Human checkpoint** - the app waits for you  \n"
    "📧 E-mails are **mocked** (stored in the Mailbox tab & DB)"
)


def render_sidebar() -> LLMClient:
    with st.sidebar:
        _processes()
        st.divider()
        _rfp_settings()
        st.divider()
        client = _llm_settings()
        st.divider()
        st.markdown(LEGEND)
    return client


def _processes() -> None:
    st.header("📂 Processes")
    if st.button("➕ New RFP", width="stretch"):
        new_process()
        st.rerun()
    processes = open_processes()
    if not processes:
        st.caption("Processes are saved here once their analysis starts.")
        return
    labels = {p.id: f"#{p.id} · {p.rfp_name} · {STAGE_LABELS[Stage(p.stage)]}" for p in processes}
    ids = list(labels)
    current = st.session_state.process_id
    choice = st.selectbox(
        "Open processes",
        ids,
        index=ids.index(current) if current in ids else None,
        format_func=labels.get,
        placeholder="Resume a process…",
    )
    if choice is not None and choice != current:
        switch_process(choice)
        st.rerun()


def _rfp_settings() -> None:
    ss = st.session_state
    st.header("⚙️ RFP settings")
    at_ingest = is_active(Stage.INGEST)
    upload = st.file_uploader(
        "RFP workbook (.xlsx)",
        type=["xlsx"],
        key=editor_key("upload"),
        disabled=not at_ingest,
        help="Leave empty to use the mock data. Fixed once the analysis starts.",
    )
    if at_ingest:
        ss.source_file = upload.getvalue() if upload else None
    ss.rfp_name = st.text_input("RFP name", ss.get("rfp_name", "Air Freight RFP 2026"))
    ss.shipper_name = st.text_input("Shipper contact", ss.get("shipper_name", ""))
    ss.shipper_email = st.text_input(
        "Shipper e-mail", ss.get("shipper_email", config.DEFAULT_SHIPPER_EMAIL)
    )


def _llm_settings() -> LLMClient:
    st.subheader("🧠 AI engine")
    available = gemini_configured(config.GEMINI_API_KEY)
    use_llm = st.toggle("Use Gemini LLM", value=available, disabled=not available)
    if available:
        st.caption(f"Models (fallback order): {', '.join(config.GEMINI_MODELS)}")
    else:
        st.caption("No `GEMINI_API_KEY` found - running with deterministic rules/regex fallbacks.")
    return gemini_client() if use_llm else OfflineClient()

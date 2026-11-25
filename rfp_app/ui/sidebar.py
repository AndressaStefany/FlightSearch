"""Sidebar: RFP settings, LLM switch, legend and reset."""

from __future__ import annotations

import streamlit as st
from streamlit.runtime.uploaded_file_manager import UploadedFile

from .. import config
from ..llm import LLMClient, OfflineClient, gemini_configured
from .state import gemini_client, reset_pipeline

LEGEND = (
    "**Legend**  \n🤖 AI agent step  \n🧑‍💼 **Human checkpoint** - the app waits for you  \n"
    "📧 E-mails are **mocked** (stored in the Mailbox tab & DB)"
)


def render_sidebar() -> tuple[UploadedFile | None, LLMClient]:
    with st.sidebar:
        upload = _rfp_settings()
        st.divider()
        client = _llm_settings()
        st.divider()
        _legend_and_reset()
    return upload, client


def _rfp_settings() -> UploadedFile | None:
    ss = st.session_state
    st.header("⚙️ RFP settings")
    upload = st.file_uploader(
        "RFP workbook (.xlsx)", type=["xlsx"], help="Leave empty to use the mock data"
    )
    ss.rfp_name = st.text_input("RFP name", ss.get("rfp_name", "Air Freight RFP 2026"))
    ss.shipper_name = st.text_input("Shipper contact", ss.get("shipper_name", ""))
    ss.shipper_email = st.text_input(
        "Shipper e-mail", ss.get("shipper_email", config.DEFAULT_SHIPPER_EMAIL)
    )
    return upload


def _llm_settings() -> LLMClient:
    st.subheader("🧠 AI engine")
    available = gemini_configured(config.GEMINI_API_KEY)
    use_llm = st.toggle("Use Gemini LLM", value=available, disabled=not available)
    if available:
        st.caption(f"Models (fallback order): {', '.join(config.GEMINI_MODELS)}")
    else:
        st.caption("No `GEMINI_API_KEY` found - running with deterministic rules/regex fallbacks.")
    return gemini_client() if use_llm else OfflineClient()


def _legend_and_reset() -> None:
    st.markdown(LEGEND)
    if st.button("🔄 Start a new RFP", width="stretch"):
        reset_pipeline()
        st.rerun()

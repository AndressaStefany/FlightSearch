"""Sidebar: process switcher, RFP settings, AI engine choice and legend."""

from __future__ import annotations

from collections.abc import Callable
from typing import NamedTuple

import streamlit as st

from ..adapters.llm import LLMClient, OfflineClient, gemini_configured, ollama_ready
from ..core import config
from .state import (
    STAGE_LABELS,
    Stage,
    gemini_client,
    new_process,
    ollama_client,
    open_processes,
    switch_process,
)

LEGEND = (
    "**Legend**  \n🟠 Current step · ✅ Done  \n"
    "🧑‍💼 **Human checkpoint** - the app waits for you  \n"
    "Panel: 🧠 LLM call · 🛠️ tool (e.g. routing) · ⚠️ needs attention  \n"
    "E-mails are **mocked** (stored in the Mailbox tab & DB)"
)


class Engine(NamedTuple):
    is_ready: Callable[[], bool]
    client: Callable[[], LLMClient]
    ready_note: str
    missing_note: str


ENGINES: dict[str, Engine] = {  # display order; the first ready engine is the default
    "Gemini (cloud)": Engine(
        lambda: gemini_configured(config.GEMINI_API_KEY),
        gemini_client,
        f"Models (fallback order): {', '.join(config.GEMINI_MODELS)}",
        "No `GEMINI_API_KEY` found in `.env`.",
    ),
    "Ollama (local)": Engine(
        lambda: ollama_ready(config.OLLAMA_HOST, config.OLLAMA_MODEL),
        ollama_client,
        f"Model `{config.OLLAMA_MODEL}` at {config.OLLAMA_HOST}",
        f"Ollama is not running at {config.OLLAMA_HOST} or `{config.OLLAMA_MODEL}` is not "
        f"pulled (`ollama pull {config.OLLAMA_MODEL}`).",
    ),
    "Rules only": Engine(lambda: True, OfflineClient, "Deterministic rules/regex, no LLM.", ""),
}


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
    st.header("Processes")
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
    st.header("RFP settings")
    ss.rfp_name = st.text_input("RFP name", ss.get("rfp_name", "Air Freight RFP 2026"))
    ss.shipper_name = st.text_input("Shipper contact", ss.get("shipper_name", ""))
    ss.shipper_email = st.text_input(
        "Shipper e-mail", ss.get("shipper_email", config.DEFAULT_SHIPPER_EMAIL)
    )


def _llm_settings() -> LLMClient:
    st.subheader("AI engine")
    ready = {name: engine.is_ready() for name, engine in ENGINES.items()}
    names = list(ENGINES)
    default = next(name for name in names if ready[name])
    choice = st.radio("LLM provider", names, index=names.index(default))
    engine = ENGINES[choice]
    if ready[choice]:
        st.caption(engine.ready_note)
        return engine.client()
    st.warning(f"{engine.missing_note} Running with deterministic rules/regex fallbacks.")
    return OfflineClient()

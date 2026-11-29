"""Session state, shared resources and stage navigation.

All pipeline state lives in ``st.session_state`` so every human decision survives
Streamlit reruns. Each RFP is a *process*: it is saved to the DB at every stage
change, so several can run in parallel and be resumed from the sidebar.
"""

from __future__ import annotations

import io
from enum import IntEnum

import pandas as pd
import streamlit as st

from ..adapters import data_loader
from ..adapters.database import Database
from ..adapters.llm import GeminiClient, OllamaClient
from ..core import config
from ..core.agent_log import AgentLog, AgentLogger
from ..core.models import Email, ProcessRecord, ProcessSummary, RfpInfo
from ..pipeline import snapshot


class Stage(IntEnum):
    INGEST = 0
    REVIEW_LANES = 1
    PRICING_REQUEST = 2
    REVIEW_PRICES = 3
    QUOTE = 4
    CUSTOMER_REPLY = 5
    DONE = 6


STAGE_LABELS = {
    Stage.INGEST: "Ingest & analyse",
    Stage.REVIEW_LANES: "Review lanes",
    Stage.PRICING_REQUEST: "Pricing request",
    Stage.REVIEW_PRICES: "Review prices",
    Stage.QUOTE: "Quote to shipper",
    Stage.CUSTOMER_REPLY: "Shipper reply",
    Stage.DONE: "Done",
}
WAITING_FOR_HUMAN = {
    Stage.INGEST: "Load the RFP and start the AI analysis",
    Stage.REVIEW_LANES: "Review extracted requirements & proposed routes",
    Stage.PRICING_REQUEST: "Approve the e-mail to the Pricing team",
    Stage.REVIEW_PRICES: "Check the parsed prices and fill in missing ones",
    Stage.QUOTE: "Approve the quote e-mail to the shipper",
    Stage.CUSTOMER_REPLY: "Record the shipper's reply and confirm the outcome",
}
DEFAULTS = {
    "stage": Stage.INGEST,
    "lanes": None,  # one row per lane, built by workflow.analyse_rfp
    "editor_version": 0,  # bumped to reset data_editor / text_area widgets
    "pricing_request": None,
    "pricing_reply": None,
    "quote": None,
    "classification": None,
    "customer_reply": "",
    "proposal_id": None,
    "meeting": None,
    "outcome": None,
    "process_id": None,  # set once the process is first saved
    "source_file": None,  # shipper RFP workbook bytes (uploaded or mock); None = not loaded yet
}
NOT_IN_SNAPSHOT = {"editor_version", "process_id", "source_file"}  # widget keys / own DB columns
RFP_KEYS = ["rfp_name", "shipper_name", "shipper_email"]


@st.cache_resource
def get_db() -> Database:
    return Database()


@st.cache_resource
def gemini_client() -> GeminiClient:
    return GeminiClient(config.GEMINI_API_KEY, config.GEMINI_MODELS)


@st.cache_resource
def ollama_client() -> OllamaClient:
    return OllamaClient(config.OLLAMA_HOST, config.OLLAMA_MODEL, config.OLLAMA_TIMEOUT_SECONDS)


@st.cache_data
def load_transit_table() -> pd.DataFrame:
    return data_loader.load_transit()


@st.cache_data
def load_shipper_rfp(file_bytes: bytes) -> pd.DataFrame:
    return data_loader.load_rfp(io.BytesIO(file_bytes))


def mock_rfp_bytes() -> bytes:
    return config.MOCK_RFP_FILE.read_bytes()


def init_state() -> None:
    if "log" not in st.session_state:
        st.session_state.log = AgentLog(sink=get_db().log_event)
    for key, value in DEFAULTS.items():
        st.session_state.setdefault(key, value)


def new_process() -> None:
    _save_if_started()
    _clear_session()
    orchestrator().info("New RFP process - ready for a workbook")


def switch_process(process_id: int) -> None:
    _save_if_started()
    record = get_db().load_process(process_id)
    _clear_session()
    state = snapshot.decode(record.state)
    st.session_state.log.events.extend(state.pop("events"))
    st.session_state.update(state, process_id=record.id, source_file=record.source_file)
    st.session_state.stage = Stage(record.stage)
    orchestrator().info(f"Resumed process #{record.id} at '{STAGE_LABELS[record.stage]}'")


def open_processes() -> list[ProcessSummary]:
    return get_db().list_processes(before_stage=Stage.DONE)


def goto(stage: Stage) -> None:
    """The single stage transition; every transition is saved, so the process can be resumed."""
    st.session_state.stage = stage
    st.session_state.editor_version += 1
    _save_process()


def _save_if_started() -> None:
    if st.session_state.process_id is not None:
        _save_process()


def _save_process() -> None:
    ss = st.session_state
    saved_keys = [key for key in DEFAULTS if key not in NOT_IN_SNAPSHOT] + RFP_KEYS
    state = {key: ss.get(key) for key in saved_keys} | {"events": ss.log.events}
    record = ProcessRecord(
        ss.process_id, ss.get("rfp_name", ""), ss.stage, snapshot.encode(state), ss.source_file
    )
    ss.process_id = get_db().save_process(record)


def _clear_session() -> None:
    for key in list(st.session_state):
        del st.session_state[key]
    init_state()


def is_active(stage: Stage) -> bool:
    return st.session_state.stage == stage


def editor_key(prefix: str) -> str:
    return f"{prefix}_{st.session_state.editor_version}"


def orchestrator() -> AgentLogger:
    return st.session_state.log.agent("Orchestrator")


def rfp_info() -> RfpInfo:
    ss = st.session_state
    return RfpInfo(ss.get("rfp_name", ""), ss.get("shipper_name", ""), ss.get("shipper_email", ""))


def send_email(email: Email, direction: str = "OUTBOUND") -> None:
    """E-mails are mocked: they are stored in the DB and shown in the Mailbox tab."""
    get_db().log_email(email, direction, rfp_info().name)

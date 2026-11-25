"""Session state, shared resources and stage navigation.

All pipeline state lives in ``st.session_state`` so every human decision survives
Streamlit reruns.
"""

from __future__ import annotations

import io
from enum import IntEnum

import pandas as pd
import streamlit as st

from .. import config, data_loader
from ..agent_log import AgentLog, AgentLogger
from ..database import Database
from ..llm import GeminiClient
from ..models import Email, RfpInfo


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
}


@st.cache_resource
def get_db() -> Database:
    return Database()


@st.cache_resource
def gemini_client() -> GeminiClient:
    return GeminiClient(config.GEMINI_API_KEY, config.GEMINI_MODELS)


@st.cache_data
def load_data(file_bytes: bytes | None) -> tuple[pd.DataFrame, pd.DataFrame]:
    def source():
        return config.DEFAULT_RFP_FILE if file_bytes is None else io.BytesIO(file_bytes)

    return data_loader.load_rfp(source()), data_loader.load_transit(source())


def init_state() -> None:
    if "log" not in st.session_state:
        st.session_state.log = AgentLog(sink=get_db().log_event)
    for key, value in DEFAULTS.items():
        st.session_state.setdefault(key, value)


def reset_pipeline() -> None:
    for key in [key for key in st.session_state if key != "log"]:
        del st.session_state[key]
    st.session_state.log.clear()
    orchestrator().info("Pipeline reset - ready for a new RFP")


def goto(stage: Stage) -> None:
    st.session_state.stage = stage
    st.session_state.editor_version += 1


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

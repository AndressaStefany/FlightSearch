"""Small reusable Streamlit building blocks."""

from __future__ import annotations

import streamlit as st

from ..models import Email
from .state import Stage, editor_key, is_active

HUMAN_ICON = "🧑‍💼"


def human_checkpoint(instructions: str) -> None:
    st.badge("Human checkpoint", icon=HUMAN_ICON, color="orange")
    st.info(instructions, icon=HUMAN_ICON)


def step_expander(stage: Stage, title: str):
    """Expander for a workflow step, open only while it is the active step."""
    current = st.session_state.stage
    status = "✅" if stage < current else "🟠"
    return st.expander(f"{status} Step {stage + 1} · {title}", expanded=stage == current)


def email_editor(email: Email, stage: Stage, key_prefix: str) -> str:
    """Show an e-mail draft, editable while ``stage`` is active; returns the body."""
    st.text_input("To", email.recipient, disabled=True, key=f"{key_prefix}_to")
    st.text_input("Subject", email.subject, disabled=True, key=f"{key_prefix}_subject")
    return st.text_area(
        "Body",
        email.body,
        height=340,
        disabled=not is_active(stage),
        key=editor_key(f"{key_prefix}_body"),
    )

"""Small reusable Streamlit building blocks."""

from __future__ import annotations

import streamlit as st

from ..core.models import Email
from .state import Stage, editor_key, is_active

HUMAN_ICON = "🧑‍💼"


def human_checkpoint(instructions: str) -> None:
    st.badge("Human checkpoint", icon=HUMAN_ICON, color="orange")
    st.info(instructions, icon=HUMAN_ICON)


def action_button(label: str, key: str, *, disabled: bool = False, **options) -> bool:
    """A button that is greyed out while its action runs; True in the run its click started.

    Streamlit keeps buttons clickable during a run, and a second click interrupts the run and
    starts the action again (an e-mail sent twice, a proposal saved twice). The click is recorded
    by a callback before the rerun, so the button is already disabled when the action starts.
    """
    clicked_key = f"{key}_clicked"
    clicked = st.session_state.pop(clicked_key, False)
    st.button(
        label,
        key=key,
        disabled=disabled or clicked,
        on_click=_record_click,
        args=(clicked_key,),
        **options,
    )
    return clicked


def _record_click(clicked_key: str) -> None:
    st.session_state[clicked_key] = True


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

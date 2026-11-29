"""Agent orchestration panel and the progress stepper."""

from __future__ import annotations

import streamlit as st

from .state import STAGE_LABELS, WAITING_FOR_HUMAN, Stage

PANEL_HEIGHT = 640


def orchestration_panel() -> None:
    st.subheader("Agent orchestration")
    waiting_for = WAITING_FOR_HUMAN.get(st.session_state.stage)
    if waiting_for:
        st.warning(f"**Waiting for human:** {waiting_for}", icon="🧑‍💼")
    else:
        st.success("Pipeline complete", icon="✅")
    with st.container(height=PANEL_HEIGHT, border=True):
        _event_feed()


def stepper() -> None:
    stage = st.session_state.stage
    st.progress(stage / Stage.DONE)
    for column, (step, label) in zip(
        st.columns(len(STAGE_LABELS)), STAGE_LABELS.items(), strict=True
    ):
        done = step < stage or stage == Stage.DONE  # reaching Done completes the pipeline
        mark = "✅" if done else ("🟠" if step == stage else "⚪")
        column.markdown(
            f"<div style='text-align:center;font-size:0.8rem'>{mark}<br>{label}</div>",
            unsafe_allow_html=True,
        )


def _event_feed() -> None:
    events = st.session_state.log.events
    if not events:
        st.caption("No activity yet. Start the analysis to see the agents at work.")
    for event in reversed(events):
        st.markdown(f"`{event.timestamp}` {event.icon} **{event.agent}** — {event.message}")
        if event.detail:
            st.caption(event.detail)

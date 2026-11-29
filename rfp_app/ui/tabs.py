"""Secondary tabs: mock mailbox, database browser and live pipeline diagram."""

from __future__ import annotations

import streamlit as st

from ..adapters.database import TABLES
from ..core import config
from . import diagram
from .state import STAGE_LABELS, Stage, get_db

TABLE_HEIGHT = 420


def mailbox_tab() -> None:
    emails = get_db().read_table("emails")
    if emails.empty:
        st.caption("No e-mails yet.")
        return
    st.caption("All e-mails are mocked - nothing leaves this machine. Newest first.")
    for email in emails.itertuples():
        arrow = "📤" if email.direction == "OUTBOUND" else "📥"
        with st.expander(f"{arrow} {email.created_at} · {email.subject}"):
            st.markdown(f"**From:** {email.sender}  \n**To:** {email.recipient}")
            st.code(email.body, language=None, wrap_lines=True)


def database_tab() -> None:
    table = st.selectbox("Table", TABLES)
    rows = get_db().read_table(table)
    if table == "processes":
        rows["stage"] = [STAGE_LABELS[Stage(stage)] for stage in rows["stage"]]
    st.dataframe(rows, hide_index=True, height=TABLE_HEIGHT)
    st.download_button(
        "⬇️ Export CSV", rows.to_csv(index=False), file_name=f"{table}.csv", mime="text/csv"
    )
    st.caption(f"SQLite file: `{config.DB_PATH}`")


def pipeline_tab() -> None:
    st.caption(
        "Live view - green = done, amber = current step, grey = pending. Boxes = AI agents, "
        "hexagons = human checkpoints, notes = external parties, cylinders = system actions."
    )
    st.graphviz_chart(diagram.pipeline_dot(st.session_state.stage))

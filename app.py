"""Air Freight RFP Copilot - Streamlit entry point.

Run with:  streamlit run app.py

Sidebar: open RFP processes (several can run in parallel) and settings.
Left: the step-by-step workflow with explicit human checkpoints, plus Mailbox /
Database / Pipeline tabs. Right: the "Agent orchestration" panel.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from rfp_app.core import config
from rfp_app.core.context import AgentContext
from rfp_app.ui.analysis_steps import step_ingest, step_review_lanes
from rfp_app.ui.closing_steps import step_customer_reply, step_done, step_quote
from rfp_app.ui.panel import orchestration_panel, stepper
from rfp_app.ui.pricing_steps import step_pricing_request, step_review_prices
from rfp_app.ui.sidebar import render_sidebar
from rfp_app.ui.state import Stage, init_state, load_transit_table
from rfp_app.ui.tabs import database_tab, mailbox_tab, pipeline_tab

MISSING_TRANSIT_TABLE = (
    "Transit table not found at `{path}`. The challenge workbook is not in the repository: "
    "copy it there (see the README) or point `RFP_TRANSIT_FILE` to another workbook."
)


def render_workflow(transit: pd.DataFrame, ctx: AgentContext) -> None:
    later_steps = [
        (Stage.REVIEW_LANES, lambda: step_review_lanes(transit, ctx)),
        (Stage.PRICING_REQUEST, lambda: step_pricing_request(ctx)),
        (Stage.REVIEW_PRICES, lambda: step_review_prices(ctx)),
        (Stage.QUOTE, step_quote),
        (Stage.CUSTOMER_REPLY, lambda: step_customer_reply(ctx)),
        (Stage.DONE, step_done),
    ]
    step_ingest(transit, ctx)
    for unlocked_at, render in later_steps:
        if st.session_state.stage >= unlocked_at:
            render()


def main() -> None:
    st.set_page_config(page_title="Air Freight RFP Copilot", page_icon="✈️", layout="wide")
    init_state()
    llm_client = render_sidebar()
    try:
        transit = load_transit_table()
    except FileNotFoundError:
        st.error(MISSING_TRANSIT_TABLE.format(path=config.TRANSIT_FILE))
        st.stop()
    except ValueError as error:
        st.error(f"Could not read the transit table ({config.TRANSIT_FILE}): {error}")
        st.stop()
    render_page(transit, AgentContext(llm=llm_client, log=st.session_state.log))


def render_page(transit: pd.DataFrame, ctx: AgentContext) -> None:
    st.title("Air Freight RFP Copilot")
    st.caption(
        "AI-assisted proposal development: requirements → routing → pricing → quote → kick-off"
    )
    workflow_col, panel_col = st.columns([2.4, 1], gap="large")
    with panel_col:
        orchestration_panel()
    with workflow_col:
        stepper()
        render_tabs(transit, ctx)


def render_tabs(transit: pd.DataFrame, ctx: AgentContext) -> None:
    tabs = st.tabs(["Workflow", "Mailbox", "Database", "Pipeline"])
    renderers = [
        lambda: render_workflow(transit, ctx),
        mailbox_tab,
        database_tab,
        pipeline_tab,
    ]
    for tab, render in zip(tabs, renderers, strict=True):
        with tab:
            render()


main()

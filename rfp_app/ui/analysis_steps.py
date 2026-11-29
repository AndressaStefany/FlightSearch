"""Steps 1-2: ingest & analyse the RFP, then human review of lanes and routes."""

from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from ..adapters import data_loader
from ..agents import pricing
from ..core import config
from ..core.context import AgentContext
from ..pipeline import workflow
from . import diagram
from .state import (
    Stage,
    editor_key,
    goto,
    is_active,
    load_shipper_rfp,
    mock_rfp_bytes,
    orchestrator,
    rfp_info,
)
from .widgets import action_button, human_checkpoint, step_expander

PREVIEW_HEIGHT = 220
EDITOR_HEIGHT = 420
EDITABLE_LANE_COLUMNS = ("include", "requested_reqs", "use_fastest")
LANE_COLUMNS = [
    "flag", "include", "lane_id", "origin", "destination", "tons", "max_days", "requested_reqs",
    "route", "total_days", "within_deadline", "fulfilled_requirements", "unfulfilled_requirements",
    "use_fastest", "alt_route", "alt_days", "alt_unfulfilled", "raw_email",
    "extraction_source",
]  # fmt: skip
FLAG = "🚩"
MOCK_HELP = "Demo data provided with the challenge"
MOCK_MISSING_HELP = (
    f"Not available: copy the challenge workbook to {config.MOCK_RFP_FILE} (see the README)"
)
NO_RFP_YET = "No shipper RFP yet: upload the workbook above or switch on **Use mock RFP**."
REVIEW_INSTRUCTIONS = (
    "Check the AI's work. You can **edit requested requirements**, **exclude lanes** from the "
    "quote, or tick **Use fastest** to trade requirement compliance for speed when a compliant "
    f"route is too slow. Rows flagged {FLAG} need your attention (extraction disagreement, "
    "missing services, deadline breach)."
)


# ---- Step 1 ---------------------------------------------------------------- #
def step_ingest(transit: pd.DataFrame, ctx: AgentContext) -> None:
    with step_expander(Stage.INGEST, "Load the shipper RFP & run the AI analysis"):
        if is_active(Stage.INGEST):
            _rfp_source_controls()
        rfp = _shipper_rfp()
        _dataset_overview(rfp, transit)
        if rfp is not None and is_active(Stage.INGEST):
            _analysis_trigger(rfp, transit, ctx)


def _rfp_source_controls() -> None:
    """The process starts empty: its input is an uploaded RFP or, for demos, the mock one."""
    upload = st.file_uploader(
        "Shipper RFP workbook (.xlsx)",
        type=["xlsx"],
        key=editor_key("upload"),
        help=f"Needs a '{config.RFP_SHEET}' sheet with the same columns as the mock file.",
    )
    mock_available = config.MOCK_RFP_FILE.exists()
    use_mock = st.toggle(
        "Use mock RFP",
        key=editor_key("use_mock"),
        disabled=upload is not None or not mock_available,
        help=MOCK_HELP if mock_available else MOCK_MISSING_HELP,
    )
    if upload is not None:
        st.session_state.source_file = upload.getvalue()
    else:
        st.session_state.source_file = mock_rfp_bytes() if use_mock else None


def _shipper_rfp() -> pd.DataFrame | None:
    source = st.session_state.source_file
    if source is None:
        return None
    try:
        return load_shipper_rfp(source)
    except ValueError as error:
        st.error(f"Could not read the RFP workbook: {error}")
        return None


def _analysis_trigger(rfp: pd.DataFrame, transit: pd.DataFrame, ctx: AgentContext) -> None:
    lane_count = st.slider(
        "Lanes to process", 1, len(rfp), len(rfp), help="Use fewer lanes for a faster demo"
    )
    st.badge("Human trigger", icon="🧑‍💼", color="orange")
    label = "🚀 Run AI analysis (extract requirements + plan routes)"
    if action_button(label, "run_analysis", type="primary"):
        with st.spinner("Agents working…"):
            _run_analysis(rfp.head(lane_count), transit, ctx)
        st.rerun()


def _dataset_overview(rfp: pd.DataFrame | None, transit: pd.DataFrame) -> None:
    lanes_col, tons_col, legs_col, airports_col = st.columns(4)
    if rfp is not None:
        lanes_col.metric("Lanes in RFP", len(rfp))
        tons_col.metric("Total tons", f"{rfp['tons'].sum():,.0f}")
    legs_col.metric("Flight legs operated", len(transit))
    airports_col.metric("Airports", len(set(transit.origin) | set(transit.destination)))
    rfp_tab, transit_tab = st.tabs(["Shipper RFP", "Transit Table"])
    if rfp is None:
        rfp_tab.info(NO_RFP_YET)
    else:
        rfp_tab.dataframe(rfp, hide_index=True, height=PREVIEW_HEIGHT)
    transit_tab.dataframe(
        transit.drop(columns=["raw_capabilities"]), hide_index=True, height=PREVIEW_HEIGHT
    )


def _run_analysis(rfp: pd.DataFrame, transit: pd.DataFrame, ctx: AgentContext) -> None:
    orchestrator().start(f"New RFP received: {len(rfp)} lanes")
    lanes = workflow.analyse_rfp(rfp, transit, ctx)
    if not st.session_state.get("shipper_name"):
        st.session_state.shipper_name = workflow.dominant_contact(lanes)
    st.session_state.lanes = lanes
    orchestrator().human("Waiting for human review of requirements & routes")
    goto(Stage.REVIEW_LANES)


# ---- Step 2 ---------------------------------------------------------------- #
def step_review_lanes(transit: pd.DataFrame, ctx: AgentContext) -> None:
    lanes = st.session_state.lanes
    active = is_active(Stage.REVIEW_LANES)
    with step_expander(Stage.REVIEW_LANES, "Review requirements & routes"):
        _lane_metrics(lanes)
        view = _review_view(lanes)
        if active:
            human_checkpoint(REVIEW_INSTRUCTIONS)
            view = _flag_filter(view)
        edited = _lanes_editor(view, transit)
        _route_inspector(lanes)
        if active:
            _lane_review_actions(edited, transit, ctx)


def _lane_metrics(lanes: pd.DataFrame) -> None:
    total_col, ok_col, flagged_col, unrouted_col = st.columns(4)
    total_col.metric("Lanes", len(lanes))
    ok_col.metric("Fully compliant", int((~lanes["requires_human_review"]).sum()))
    flagged_col.metric("Flagged for review", int(lanes["requires_human_review"].sum()))
    unrouted_col.metric("No route", int((lanes["num_legs"] == 0).sum()))


def _review_view(lanes: pd.DataFrame) -> pd.DataFrame:
    flagged = lanes["requires_human_review"] | lanes["needs_review"]
    reasons = (lanes["extraction_note"] + " " + lanes["routing_note"]).str.strip()
    return lanes.assign(flag=np.where(flagged, (FLAG + " " + reasons).str.strip(), ""))


def _flag_filter(view: pd.DataFrame) -> pd.DataFrame:
    only_flagged = st.toggle("Show only flagged lanes", value=False)
    return view[view["flag"] != ""] if only_flagged else view


def _lanes_editor(view: pd.DataFrame, transit: pd.DataFrame) -> pd.DataFrame:
    read_only = [column for column in LANE_COLUMNS if column not in EDITABLE_LANE_COLUMNS]
    return st.data_editor(
        view[LANE_COLUMNS],
        key=editor_key("lanes_editor"),
        hide_index=True,
        disabled=read_only if is_active(Stage.REVIEW_LANES) else True,
        height=EDITOR_HEIGHT,
        column_config=_lane_column_config(data_loader.valid_services(transit)),
    )


def _lane_column_config(services: list[str]) -> dict:
    days = st.column_config.NumberColumn
    return {
        "flag": st.column_config.TextColumn(
            FLAG, width="medium", help="Why the lane needs review; click a cell to read it all"
        ),
        "include": st.column_config.CheckboxColumn(
            "Include", help="Include this lane in the quote"
        ),
        "requested_reqs": st.column_config.MultiselectColumn(
            "Requested (editable)", options=services, width="large"
        ),
        "fulfilled_requirements": st.column_config.ListColumn("Fulfilled"),
        "unfulfilled_requirements": st.column_config.ListColumn("NOT fulfilled"),
        "within_deadline": st.column_config.CheckboxColumn("On time"),
        "total_days": days("Days", format="%.0f"),
        "max_days": days("Max days", format="%.0f"),
        "use_fastest": st.column_config.CheckboxColumn(
            "Use fastest", help="Swap to the faster alternative route"
        ),
        "alt_route": "Faster alternative",
        "alt_days": days("Alt days", format="%.0f"),
        "alt_unfulfilled": st.column_config.ListColumn(
            "Alt NOT fulfilled", help="Requested services the faster alternative cannot provide"
        ),
        "raw_email": st.column_config.TextColumn("Shipper email", width="large"),
    }


def _route_inspector(lanes: pd.DataFrame) -> None:
    with st.popover("🗺️ Inspect a route"):
        by_id = lanes.set_index("lane_id")
        lane_id = st.selectbox(
            "Lane", by_id.index, format_func=lambda i: f"Lane {i}: {by_id.at[i, 'route']}"
        )
        lane = by_id.loc[lane_id]
        if not lane["legs"]:
            st.error("No route in the network for this lane.")
            return
        st.graphviz_chart(diagram.route_dot(lane["legs"], list(lane["requested_reqs"])))
        st.dataframe(pd.DataFrame(lane["legs"]), hide_index=True)


def _lane_review_actions(edited: pd.DataFrame, transit: pd.DataFrame, ctx: AgentContext) -> None:
    lanes = st.session_state.lanes
    reviewed = workflow.apply_lane_edits(lanes, edited)
    changed = workflow.changed_requirement_ids(lanes, edited)
    replan_col, approve_col = st.columns(2)
    with replan_col:
        replan_label = f"🔁 Re-plan routes ({len(changed)} requirement edits)"
        if action_button(replan_label, "replan", disabled=not changed):
            orchestrator().human(f"Human edited requirements on lanes {changed}")
            _replan(reviewed, transit, ctx)
    with approve_col:
        approve_label = "✅ Approve lanes & draft pricing request"
        approve_help = "Re-plan first if you edited requirements" if changed else None
        approve = action_button(
            approve_label,
            "approve_lanes",
            disabled=bool(changed),
            type="primary",
            help=approve_help,
        )
    if approve:
        _approve_lanes(reviewed, ctx)


def _replan(reviewed: pd.DataFrame, transit: pd.DataFrame, ctx: AgentContext) -> None:
    st.session_state.lanes = workflow.replan(reviewed, transit, ctx.log)
    st.session_state.editor_version += 1
    st.rerun()


def _approve_lanes(reviewed: pd.DataFrame, ctx: AgentContext) -> None:
    overrides = int(reviewed["use_fastest"].sum())
    lanes = workflow.apply_fastest_overrides(reviewed)
    excluded = lanes.loc[~lanes["include"], "lane_id"].tolist()
    orchestrator().human(
        "Human approved lanes",
        f"{len(excluded)} excluded {excluded}; {overrides} fastest-route overrides",
    )
    st.session_state.lanes = lanes
    quote_lanes = workflow.included(lanes)
    st.session_state.pricing_request = pricing.compose_pricing_request(quote_lanes, rfp_info())
    ctx.log.agent(pricing.AGENT).tool(
        f"Drafted pricing request e-mail for {len(quote_lanes)} lanes"
    )
    orchestrator().human("Waiting for human approval to e-mail the Pricing team")
    goto(Stage.PRICING_REQUEST)
    st.rerun()

"""Pure pipeline logic behind the UI: analysis, human edits and overrides.

Everything here takes and returns DataFrames (one row per lane) and never touches
Streamlit, so it can be tested without a browser.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..adapters import data_loader
from ..agents import extraction, routing
from ..core.agent_log import AgentLog
from ..core.context import AgentContext

ROUTING_COLUMNS = [
    "path", "legs", "num_legs", "route", "total_days", "within_deadline", "fulfilled_requirements",
    "unfulfilled_requirements", "requires_human_review", "routing_note",
    "alt_route", "alt_days", "alt_legs", "alt_fulfilled", "alt_unfulfilled",
]  # fmt: skip
ROUTING_INPUT_COLUMNS = ["lane_id", "origin", "destination", "max_days", "requested_reqs"]
FASTEST_OVERRIDE_NOTE = "Human chose fastest route over full requirement compliance"


def analyse_rfp(rfp: pd.DataFrame, transit: pd.DataFrame, ctx: AgentContext) -> pd.DataFrame:
    """Extraction + routing for every lane, with the review columns the UI edits."""
    services = data_loader.valid_services(transit)
    ctx.log.agent("Data Loader").tool(
        "Standardised RFP & Transit Table", f"Services in network: {services}"
    )
    lanes = rfp.merge(extraction.extract_requirements(rfp, services, ctx), on="lane_id")
    lanes = lanes.merge(routing.plan_all_routes(lanes, transit, ctx.log), on="lane_id")
    return lanes.assign(include=lanes["num_legs"] > 0, use_fastest=False, override_note="")


def replan(lanes: pd.DataFrame, transit: pd.DataFrame, log: AgentLog) -> pd.DataFrame:
    """Re-run routing after a human edited the requested requirements."""
    routes = routing.plan_all_routes(lanes[ROUTING_INPUT_COLUMNS], transit, log)
    return lanes.drop(columns=ROUTING_COLUMNS).merge(routes, on="lane_id")


def apply_fastest_overrides(lanes: pd.DataFrame) -> pd.DataFrame:
    """Swap every lane ticked "use fastest" to its faster, less compliant alternative."""
    records = lanes.to_dict("records")
    return pd.DataFrame(
        [
            _swap_to_fastest(lane) if lane["use_fastest"] and lane["alt_route"] else lane
            for lane in records
        ]
    )


def changed_requirement_ids(lanes: pd.DataFrame, edited: pd.DataFrame) -> list[int]:
    current = lanes.set_index("lane_id")["requested_reqs"]
    return [
        lane_id
        for lane_id, reqs in edited.set_index("lane_id")["requested_reqs"].items()
        if sorted(as_list(reqs)) != sorted(as_list(current[lane_id]))
    ]


def apply_lane_edits(lanes: pd.DataFrame, edited: pd.DataFrame) -> pd.DataFrame:
    """Copy the reviewer's include / use-fastest / requirement edits into ``lanes``."""
    edits = edited.set_index("lane_id")
    merged = lanes.set_index("lane_id")
    for column in ("include", "use_fastest"):
        merged.loc[edits.index, column] = edits[column].astype(bool)
    for lane_id, reqs in edits["requested_reqs"].items():
        merged.at[lane_id, "requested_reqs"] = as_list(reqs)
    return merged.reset_index()


def merge_prices(lanes: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    stale = [column for column in prices.columns if column != "lane_id" and column in lanes.columns]
    return lanes.drop(columns=stale).merge(prices, on="lane_id", how="left")


def changed_price_ids(lanes: pd.DataFrame, edited: pd.DataFrame) -> list[int]:
    edits = edited.set_index("lane_id")["price_per_ton"]
    current = lanes.set_index("lane_id").loc[edits.index, "price_per_ton"]
    return edits.index[(edits != current) & edits.notna()].tolist()


def apply_price_edits(lanes: pd.DataFrame, edited: pd.DataFrame) -> pd.DataFrame:
    """Copy reviewed prices/inclusions into ``lanes``; hand-typed prices are marked "Human"."""
    human_priced = changed_price_ids(lanes, edited)
    edits = edited.set_index("lane_id")
    merged = lanes.set_index("lane_id")
    merged.loc[edits.index, "include"] = edits["include"].astype(bool)
    merged.loc[edits.index, "price_per_ton"] = edits["price_per_ton"]
    merged.loc[human_priced, "price_source"] = "Human"
    return merged.reset_index()


def included(lanes: pd.DataFrame) -> pd.DataFrame:
    return lanes[lanes["include"]]


def dominant_contact(lanes: pd.DataFrame) -> str:
    """Most frequent signature across the shipper's emails ("" when none is signed)."""
    names = lanes["shipper_contact"].replace("", np.nan).dropna()
    return "" if names.empty else str(names.mode().iat[0])


def as_list(value: object) -> list[str]:
    """Normalise list-like cells coming back from ``st.data_editor``."""
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if isinstance(value, list | tuple):
        return [str(item) for item in value]
    if isinstance(value, str):
        return [item.strip() for item in value.replace(";", ",").split(",") if item.strip()]
    return []


def _swap_to_fastest(lane: dict) -> dict:
    request = routing.LaneRequest(
        lane["origin"], lane["destination"], lane["max_days"], tuple(lane["requested_reqs"])
    )
    return {
        **lane,
        **routing.route_fields(lane["alt_legs"], request),
        "use_fastest": False,
        "alt_route": "",
        "alt_legs": [],
        "override_note": FASTEST_OVERRIDE_NOTE,
    }

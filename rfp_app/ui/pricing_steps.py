"""Steps 3-4: e-mail the Pricing team, then human review of the parsed prices."""

from __future__ import annotations

from dataclasses import replace

import pandas as pd
import streamlit as st

from ..agents import emails, pricing
from ..core.context import AgentContext
from ..pipeline import workflow
from .state import Stage, editor_key, goto, is_active, orchestrator, rfp_info, send_email
from .widgets import action_button, email_editor, human_checkpoint, step_expander

REPLY_HEIGHT = 260
EDITOR_HEIGHT = 380
PRICE_COLUMNS = [
    "include", "lane_id", "origin", "destination", "tons", "route", "fulfilled_requirements",
    "price_per_ton", "pricing_note", "price_source",
]  # fmt: skip
EDITABLE_PRICE_COLUMNS = ("include", "price_per_ton")


# ---- Step 3 ---------------------------------------------------------------- #
def step_pricing_request(ctx: AgentContext) -> None:
    active = is_active(Stage.PRICING_REQUEST)
    with step_expander(Stage.PRICING_REQUEST, "Request pricing from the Pricing team"):
        if active:
            human_checkpoint("Review / edit the e-mail before it is sent to the Pricing team.")
        body = email_editor(
            st.session_state.pricing_request, Stage.PRICING_REQUEST, "pricing_request"
        )
        if active and action_button("📤 Send to Pricing team", "send_pricing", type="primary"):
            _send_pricing_request(body, ctx)


def _send_pricing_request(body: str, ctx: AgentContext) -> None:
    request = replace(st.session_state.pricing_request, body=body)
    st.session_state.pricing_request = request
    send_email(request)
    mail = ctx.log.agent("Mail Service")
    mail.tool(f"E-mail sent to {request.recipient}", request.subject)

    ctx.log.agent("Pricing Team (simulated)").info("Generating mock pricing response…")
    reply = pricing.mock_pricing_reply(
        workflow.included(st.session_state.lanes), seed=len(ctx.log.events)
    )
    reply = replace(reply, subject=f"RE: {request.subject}")
    st.session_state.pricing_reply = reply
    send_email(reply, "INBOUND")
    mail.tool("Reply received from Pricing team", reply.subject)
    _parse_reply(reply.body, ctx)
    goto(Stage.REVIEW_PRICES)
    st.rerun()


def _parse_reply(text: str, ctx: AgentContext) -> None:
    lanes = st.session_state.lanes
    with st.spinner("Pricing agent is reading the reply…"):
        prices = pricing.parse_pricing_reply(
            text, workflow.included(lanes)["lane_id"].tolist(), ctx
        )
    st.session_state.lanes = workflow.merge_prices(lanes, prices)
    orchestrator().human("Waiting for human price review")


# ---- Step 4 ---------------------------------------------------------------- #
def step_review_prices(ctx: AgentContext) -> None:
    active = is_active(Stage.REVIEW_PRICES)
    with step_expander(Stage.REVIEW_PRICES, "Review recommended prices"):
        _pricing_reply_viewer(ctx)
        quote_lanes = workflow.included(st.session_state.lanes)
        _price_metrics(quote_lanes)
        if active:
            _price_instructions(int(quote_lanes["price_per_ton"].isna().sum()))
        edited = _price_editor(quote_lanes)
        if active:
            _approve_prices_button(edited, ctx)


def _pricing_reply_viewer(ctx: AgentContext) -> None:
    active = is_active(Stage.REVIEW_PRICES)
    reply = st.session_state.pricing_reply
    with st.expander("📨 Pricing team reply (unstructured)", expanded=False):
        text = st.text_area(
            "You can paste a real reply here and re-parse it",
            reply.body,
            height=REPLY_HEIGHT,
            disabled=not active,
            key=editor_key("pricing_reply"),
        )
        if active and action_button("🔁 Re-parse reply", "reparse"):
            st.session_state.pricing_reply = replace(reply, body=text)
            _parse_reply(text, ctx)
            st.session_state.editor_version += 1
            st.rerun()


def _price_metrics(quote_lanes: pd.DataFrame) -> None:
    missing = int(quote_lanes["price_per_ton"].isna().sum())
    priced_col, average_col, value_col = st.columns(3)
    priced_col.metric("Lanes priced", f"{len(quote_lanes) - missing}/{len(quote_lanes)}")
    average_col.metric(
        "Avg USD/ton",
        f"{quote_lanes['price_per_ton'].mean():,.0f}" if missing < len(quote_lanes) else "—",
    )
    value_col.metric("Quote value (USD)", f"{pricing.total_value(quote_lanes):,.0f}")


def _price_instructions(missing: int) -> None:
    if missing:
        human_checkpoint(
            f"**{missing} lane(s) have no price.** Enter a price or untick *Include* "
            "to drop them from the quote."
        )
    else:
        human_checkpoint("All lanes priced. Adjust any price if needed, then approve.")


def _price_editor(quote_lanes: pd.DataFrame) -> pd.DataFrame:
    read_only = [column for column in PRICE_COLUMNS if column not in EDITABLE_PRICE_COLUMNS]
    return st.data_editor(
        quote_lanes[PRICE_COLUMNS],
        key=editor_key("price_editor"),
        hide_index=True,
        height=EDITOR_HEIGHT,
        disabled=read_only if is_active(Stage.REVIEW_PRICES) else True,
        column_config={
            "include": st.column_config.CheckboxColumn("Include"),
            "price_per_ton": st.column_config.NumberColumn(
                "USD / ton (editable)", min_value=0.0, format="dollar"
            ),
            "fulfilled_requirements": st.column_config.ListColumn("Services"),
            "pricing_note": st.column_config.TextColumn("Pricing note", width="large"),
        },
    )


def _approve_prices_button(edited: pd.DataFrame, ctx: AgentContext) -> None:
    unpriced = edited[edited["include"] & edited["price_per_ton"].isna()]
    help_text = "Every included lane needs a price" if not unpriced.empty else None
    if action_button(
        "✅ Approve prices & draft quote",
        "approve_prices",
        type="primary",
        disabled=not unpriced.empty,
        help=help_text,
    ):
        _approve_prices(edited, ctx)


def _approve_prices(edited: pd.DataFrame, ctx: AgentContext) -> None:
    lanes = st.session_state.lanes
    hand_edited = workflow.changed_price_ids(lanes, edited)
    lanes = workflow.apply_price_edits(lanes, edited)
    st.session_state.lanes = lanes
    orchestrator().human("Human approved prices", f"{len(hand_edited)} prices edited manually")

    quote_lanes = workflow.included(lanes)
    st.session_state.quote = emails.compose_quote_email(quote_lanes, rfp_info())
    total = pricing.total_value(quote_lanes)
    ctx.log.agent(emails.AGENT).tool(
        f"Composed quote e-mail for {len(quote_lanes)} lanes", f"Estimated total USD {total:,.0f}"
    )
    orchestrator().human("Waiting for human approval to send the quote")
    goto(Stage.QUOTE)
    st.rerun()

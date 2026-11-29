"""Agent 4 - Customer communication: quote e-mail and reply classification."""

from __future__ import annotations

from typing import Literal

import pandas as pd
from pydantic import BaseModel, Field

from ..adapters.llm import StructuredRequest
from ..core import config
from ..core.context import AgentContext
from ..core.models import Email, RfpInfo
from .pricing import total_value

AGENT = "Customer Comms Agent"

MOCK_REPLIES = {
    "Accept": (
        "Hi team,\n\nThanks for the detailed proposal. We're happy with the routing and "
        "pricing and "
        "would like to go ahead. Please set up a kick-off call for next week.\n\nBest,\n{name}"
    ),
    "Request changes": (
        "Hi,\n\nThanks for the quote. Before we can sign off we need better pricing on the "
        "long-haul lanes and a solution for the services you can't cover. Could you revise?"
        "\n\nRegards,\n{name}"
    ),
    "Decline": (
        "Hello,\n\nThank you for your proposal. Unfortunately we have decided to award this "
        "business "
        "to another carrier.\n\nKind regards,\n{name}"
    ),
}
# Checked in order: a decline mentioning "proceed" must not read as an acceptance.
INTENT_KEYWORDS = {
    "declined": ["unfortunately", "decline", "another carrier", "not proceed"],
    "changes_requested": ["revise", "change", "better pricing", "before we can"],
    "accepted": ["go ahead", "accept", "happy with", "approved", "proceed"],
}

Intent = Literal["accepted", "changes_requested", "declined", "unclear"]


class ReplyClassification(BaseModel):
    intent: Intent
    summary: str = Field(description="One-sentence summary of the customer's reply.")


def compose_quote_email(lanes: pd.DataFrame, rfp: RfpInfo) -> Email:
    greeting = f"Dear {rfp.shipper_name}," if rfp.shipper_name else "Dear customer,"
    body = (
        f"{greeting}\n\n"
        f"Thank you for your Request for Proposal '{rfp.name}'. Please find our proposal for "
        f"{len(lanes)} lane(s) below.\n\n"
        + "\n\n".join(_lane_block(lane) for lane in lanes.itertuples())
        + f"\n\nEstimated total: USD {total_value(lanes):,.0f}\n"
        "Prices are per metric ton, all-in, and valid for 30 days.\n\n"
        "Please reply to this e-mail to accept the proposal - we will then schedule a kick-off "
        "meeting "
        "to plan the first shipments.\n\n"
        f"Kind regards,\nRFP Response Team\n{config.COMPANY_NAME}"
    )
    return Email(
        config.RFP_TEAM_EMAIL,
        rfp.shipper_email,
        f"Proposal: {rfp.name} - {config.COMPANY_NAME}",
        body,
    )


def mock_customer_reply(kind: str, shipper_name: str) -> str:
    return MOCK_REPLIES[kind].format(name=shipper_name or "Shipper")


def classify_customer_reply(text: str, ctx: AgentContext) -> ReplyClassification:
    logger = ctx.log.agent(AGENT)
    logger.start("Classifying the customer's reply")
    system = (
        "Classify the shipper's reply to an air-freight proposal: accepted, changes_requested, "
        "declined or unclear. Give a one-sentence summary."
    )
    result = ctx.llm.generate(StructuredRequest(AGENT, system, text, ReplyClassification), ctx.log)
    result = result or classify_by_keywords(text)
    logger.emit(
        "success" if result.intent == "accepted" else "warning",
        f"Customer intent: {result.intent}",
        result.summary,
    )
    return result


def classify_by_keywords(text: str) -> ReplyClassification:
    lowered = text.lower()
    intent = next(
        (
            intent
            for intent, words in INTENT_KEYWORDS.items()
            if any(word in lowered for word in words)
        ),
        "unclear",
    )
    return ReplyClassification(intent=intent, summary="Classified with keyword rules.")


def _lane_block(lane) -> str:
    header = f"Lane {lane.lane_id}: {lane.origin} → {lane.destination}\n"
    if not lane.num_legs:
        return (
            header + "  • Unfortunately we cannot serve this lane with our current flight network."
        )
    deadline = "within your" if lane.within_deadline else "EXCEEDS your"
    fulfilled = ", ".join(lane.fulfilled_requirements) or "—"
    unfulfilled = ", ".join(lane.unfulfilled_requirements) or "—"
    return header + (
        f"  • Route: {lane.route}\n"
        f"  • Transit time: {lane.total_days:g} days ({deadline} {lane.max_days:g}-day maximum)\n"
        f"  • Special requirements fulfilled: {fulfilled}\n"
        f"  • Special requirements NOT available: {unfulfilled}\n"
        f"  • Price: {_price_text(lane)}"
    )


def _price_text(lane) -> str:
    if pd.isna(lane.price_per_ton):
        return "price to follow"
    lane_value = lane.price_per_ton * lane.tons
    return f"USD {lane.price_per_ton:,.2f} per ton (≈ USD {lane_value:,.0f} for {lane.tons:g} t)"

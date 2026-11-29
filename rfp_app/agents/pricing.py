"""Agent 3 - Pricing-team round trip.

1. ``compose_pricing_request`` - e-mail asking the Pricing team for USD/ton per lane.
2. ``mock_pricing_reply`` - simulates the Pricing team with an *unstructured* reply
   in mixed styles, occasionally leaving a lane unpriced, like a real human would.
3. ``parse_pricing_reply`` - turns that reply back into a table (LLM + regex).
"""

from __future__ import annotations

import random
import re

import pandas as pd
from pydantic import BaseModel, Field

from ..adapters.llm import StructuredRequest
from ..core import config
from ..core.context import AgentContext
from ..core.models import Email, RfpInfo

AGENT = "Pricing Agent"
TONS_PER_KG = 1000
PRICE_MISMATCH_TOLERANCE_USD = 1.0


# ---- 1. Request ------------------------------------------------------------ #
def compose_pricing_request(lanes: pd.DataFrame, rfp: RfpInfo) -> Email:
    body = (
        "Hi Pricing team,\n\n"
        f"We are responding to the RFP '{rfp.name}' from {rfp.shipper_name or 'the shipper'}. "
        "Could you please recommend a price per ton (USD) for each lane below, including the "
        "listed special services?\n\n"
        + "\n".join(_request_line(lane) for lane in lanes.itertuples())
        + "\n\nThanks,\nRFP Response Team"
    )
    subject = f"Pricing request - {rfp.name} ({len(lanes)} lanes)"
    return Email(config.RFP_TEAM_EMAIL, config.PRICING_TEAM_EMAIL, subject, body)


def _request_line(lane) -> str:
    services = ", ".join(lane.fulfilled_requirements) or "general cargo only"
    days = f"{lane.total_days:g}d" if pd.notna(lane.total_days) else "n/a"
    legs = f"{lane.num_legs} leg{'s' if lane.num_legs != 1 else ''}"
    line = (
        f"Lane {lane.lane_id}: {lane.origin}-{lane.destination} | {lane.tons:g} t | "
        f"route {lane.route} ({days}, {legs}) | services: {services}"
    )
    if lane.unfulfilled_requirements:
        line += f" | NOT available: {', '.join(lane.unfulfilled_requirements)}"
    return line


# ---- 2. Simulated reply ---------------------------------------------------- #
def reference_price(lane) -> float:
    """Cost-plus USD/ton the simulated team starts from. ``lane`` is a lane row."""
    price = config.BASE_RATE_PER_TON + config.RATE_PER_TRANSIT_DAY * lane.total_days
    price += config.RATE_PER_EXTRA_LEG * max(lane.num_legs - 1, 0)
    price += sum(
        config.SERVICE_SURCHARGE.get(s, config.UNKNOWN_SERVICE_SURCHARGE)
        for s in lane.fulfilled_requirements
    )
    discount = next(
        (rate for min_tons, rate in config.VOLUME_DISCOUNTS if lane.tons >= min_tons), 0.0
    )
    return price * (1 - discount)


PRICE_STYLES = [
    lambda p: f"${p:,.0f} per ton",
    lambda p: f"USD {p:.0f}/t",
    lambda p: f"{p / TONS_PER_KG:.2f}k/ton",
    lambda p: f"${p / TONS_PER_KG:.2f}/kg",
    lambda p: f"{p:,.0f} dollars a tonne",
]
LINE_TEMPLATES = [
    "Lane {id} ({o}-{d}{svc}): {price}.",
    "#{id} {o} to {d}{svc} - we recommend {price}{comment}",
    "For lane {id}, {o}→{d}{svc}, go with {price}{comment}",
    "Lane {id} {o}/{d}: {price}{svc_note}.",
]
COMMENTS = [
    "",
    "",
    ". Market is tight here",
    ". Don't go lower than this",
    ". Includes fuel surcharge",
]


def mock_pricing_reply(lanes: pd.DataFrame, seed: int) -> Email:
    rng = random.Random(seed)
    body = (
        "Hey team,\n\nSee our recommendations below. "
        "All prices are per ton, all-in, valid 30 days.\n\n"
        + "\n".join(_reply_line(lane, rng) for lane in lanes.itertuples())
        + "\n\nShout if anything looks off.\nCheers,\nPricing"
    )
    return Email(config.PRICING_TEAM_EMAIL, config.RFP_TEAM_EMAIL, "RE: Pricing request", body)


def _reply_line(lane, rng: random.Random) -> str:
    if pd.isna(lane.total_days):
        lane_name = f"Lane {lane.lane_id} {lane.origin}-{lane.destination}"
        return f"{lane_name}: we don't fly this, can't price it."
    if rng.random() < config.MOCK_UNPRICED_SHARE:
        return (
            f"Lane {lane.lane_id} ({lane.origin}-{lane.destination}) - need to check capacity with "
            "network planning, will come back to you on this one."
        )
    return _priced_line(lane, rng)


def _priced_line(lane, rng: random.Random) -> str:
    noisy = reference_price(lane) * rng.uniform(*config.MOCK_PRICE_NOISE)
    price = round(noisy / config.MOCK_PRICE_ROUNDING) * config.MOCK_PRICE_ROUNDING
    services = [s.lower() for s in lane.fulfilled_requirements]
    return rng.choice(LINE_TEMPLATES).format(
        id=lane.lane_id,
        o=lane.origin,
        d=lane.destination,
        svc=f", incl. {' + '.join(services)}" if services else ", GCR",
        svc_note=f" with {', '.join(services)}" if services else " general cargo",
        price=rng.choice(PRICE_STYLES)(price),
        comment=rng.choice(COMMENTS),
    )


# ---- 3. Parse the reply ---------------------------------------------------- #
class LanePrice(BaseModel):
    lane_id: int
    price_per_ton: float | None = Field(
        description="Recommended price in USD per metric ton. Convert $/kg x1000 and 'k' x1000. "
        "null if the pricing team did not give a price for this lane."
    )
    note: str = Field(default="", description="Any caveat the pricing team mentioned, else empty.")


class PricingParse(BaseModel):
    lanes: list[LanePrice]


LANE_REF_PATTERN = re.compile(r"(?:Lane\s*|#)(\d+)", re.IGNORECASE)
PRICE_PATTERNS = [  # (pattern, multiplier to USD/ton) - first match wins
    (re.compile(r"\$\s*([\d.]+)\s*/\s*kg", re.I), TONS_PER_KG),
    (re.compile(r"([\d.]+)\s*k\s*/\s*(?:t|ton|tonne)\b", re.I), TONS_PER_KG),
    (re.compile(r"(?:\$|USD)\s*([\d,]+(?:\.\d+)?)", re.I), 1),
    (re.compile(r"([\d,]+(?:\.\d+)?)\s*dollars", re.I), 1),
]


def parse_pricing_reply(text: str, lane_ids: list[int], ctx: AgentContext) -> pd.DataFrame:
    """``lane_id, price_per_ton, pricing_note, price_source, needs_price``."""
    logger = ctx.log.agent(AGENT)
    logger.start("Parsing the Pricing team's reply")
    from_regex = regex_parse_reply(text)
    from_llm = _parse_with_llm(text, lane_ids, ctx)
    prices = pd.DataFrame(
        [_price_row(lane_id, from_llm.get(lane_id), from_regex) for lane_id in lane_ids]
    )

    missing = int(prices["needs_price"].sum())
    suffix = f" - {missing} need a human-entered price" if missing else ""
    logger.emit(
        "warning" if missing else "success",
        f"Prices extracted for {len(prices) - missing}/{len(prices)} lanes{suffix}",
    )
    return prices


def regex_parse_reply(text: str) -> dict[int, LanePrice]:
    """Deterministic parser: one lane per line."""
    parsed = (_parse_line(line) for line in text.splitlines())
    return {item.lane_id: item for item in parsed if item is not None}


def total_value(lanes: pd.DataFrame) -> float:
    """Quote value in USD (unpriced lanes count as zero)."""
    return float((lanes["price_per_ton"].fillna(0) * lanes["tons"]).sum())


def _parse_line(line: str) -> LanePrice | None:
    lane_ref = LANE_REF_PATTERN.search(line)
    if not lane_ref:
        return None
    price = next(
        (
            float(m.group(1).replace(",", "")) * factor
            for pattern, factor in PRICE_PATTERNS
            if (m := pattern.search(line))
        ),
        None,
    )
    return LanePrice(
        lane_id=int(lane_ref.group(1)), price_per_ton=price, note="" if price else line.strip()
    )


def _parse_with_llm(text: str, lane_ids: list[int], ctx: AgentContext) -> dict[int, LanePrice]:
    system = (
        "You extract structured prices from an e-mail written by an air-freight pricing team. "
        "Return one entry per lane_id requested. Express every price in USD per metric ton "
        "(e.g. '$1.95/kg' -> 1950, '2.1k/ton' -> 2100). Use null when no price was given."
    )
    request = StructuredRequest(
        AGENT, system, f"Lane IDs to extract: {lane_ids}\n\nEMAIL:\n{text}", PricingParse
    )
    parsed = ctx.llm.generate(request, ctx.log)
    return {item.lane_id: item for item in parsed.lanes} if parsed else {}


def _price_row(lane_id: int, llm_item: LanePrice | None, from_regex: dict[int, LanePrice]) -> dict:
    regex_item = from_regex.get(
        lane_id, LanePrice(lane_id=lane_id, price_per_ton=None, note="Lane not mentioned in reply")
    )
    chosen, source = (llm_item, "LLM") if llm_item else (regex_item, "Regex")
    note = chosen.note
    if llm_item and _prices_disagree(llm_item.price_per_ton, regex_item.price_per_ton):
        note = f"{note} | regex read {regex_item.price_per_ton:,.0f}".strip(" |")
    price = chosen.price_per_ton
    return {
        "lane_id": lane_id,
        "price_per_ton": round(price, 2) if price else None,
        "pricing_note": note,
        "price_source": source,
        "needs_price": not price,
    }


def _prices_disagree(llm_price: float | None, regex_price: float | None) -> bool:
    return bool(
        llm_price and regex_price and abs(llm_price - regex_price) > PRICE_MISMATCH_TOLERANCE_USD
    )

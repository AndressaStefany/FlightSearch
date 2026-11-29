"""Agent behaviour, fully offline."""

import pandas as pd
import pytest

from rfp_app.adapters import data_loader
from rfp_app.agents import emails, extraction, pricing, routing
from rfp_app.agents.routing import LaneRequest
from rfp_app.core import config
from rfp_app.core.context import AgentContext
from tests.conftest import FakeLLM


def test_loader_standardises_both_sheets(rfp, transit, services):
    assert {"lane_id", "origin", "destination", "tons", "max_days", "raw_email"} <= set(rfp.columns)
    assert transit["capabilities"].map(type).eq(list).all()
    assert "Temperature controlled (2-8 C)" in services


@pytest.mark.parametrize(
    ("email", "expected"),
    [
        ("standard general cargo is fine; no special services needed", []),
        ("please keep the goods between 2 and 8 degrees C", ["Temperature controlled (2-8 C)"]),
        ("these are high-value items, so we need secure handling", ["High-value security"]),
        (
            "dangerous-goods handling; the pieces are oversized",
            ["Dangerous goods", "Oversized cargo"],
        ),
    ],
)
def test_keyword_extraction(services, email, expected):
    assert extraction.keyword_extract(email, services) == expected


def test_llm_requirements_are_mapped_to_official_services_and_cross_checked(rfp, services):
    llm_answer = {
        "lanes": [
            {"lane_id": 1, "requested_requirements": [], "shipper_contact_name": "Maya"},
            {
                "lane_id": 2,
                "requested_requirements": ["dangerous goods", "Teleportation", "fragile"],
            },
        ]
    }
    ctx = AgentContext(llm=FakeLLM(llm_answer))

    lanes = extraction.extract_requirements(rfp.head(2), services, ctx).set_index("lane_id")

    assert lanes.at[2, "requested_reqs"] == ["Dangerous goods", "Fragile handling"]
    assert lanes.at[2, "needs_review"]  # disagrees with the keyword extractor
    assert not lanes.at[1, "needs_review"]


def test_route_satisfying_a_requirement_on_every_leg_is_chosen(toy_network):
    result = routing.plan_route(toy_network, LaneRequest("AAA", "CCC", 5, ("Fragile handling",)))
    assert result["route"] == "AAA → BBB → CCC"
    assert result["unfulfilled_requirements"] == []


def test_compliant_but_late_route_is_flagged_with_faster_alternative(toy_network):
    result = routing.plan_route(toy_network, LaneRequest("AAA", "CCC", 5, ("Dangerous goods",)))
    assert result["route"] == "AAA → CCC"
    assert result["requires_human_review"]
    assert result["alt_route"] == "AAA → BBB → CCC"


def test_incompatible_requirements_get_best_partial_fulfilment(toy_network):
    lane = LaneRequest("AAA", "CCC", 20, ("Fragile handling", "Dangerous goods"))
    result = routing.plan_route(toy_network, lane)
    assert len(result["fulfilled_requirements"]) == 1
    assert result["requires_human_review"]


def test_unreachable_lane_has_no_route(toy_network):
    assert (
        routing.plan_route(toy_network, LaneRequest("DDD", "AAA", 20, ()))["route"]
        == "No route available"
    )


def test_parsed_prices_match_the_simulated_pricing_team(routed_lanes, offline):
    reply = pricing.mock_pricing_reply(routed_lanes, seed=1)

    prices = pricing.parse_pricing_reply(reply.body, routed_lanes["lane_id"].tolist(), offline)

    lanes = routed_lanes.merge(prices, on="lane_id").dropna(subset=["price_per_ton"])
    ratio = lanes["price_per_ton"] / lanes.apply(pricing.reference_price, axis=1)
    assert ratio.between(0.90, 1.10).all()


def test_unroutable_lanes_are_never_priced(routed_lanes, offline):
    reply = pricing.mock_pricing_reply(routed_lanes, seed=1)
    prices = pricing.parse_pricing_reply(reply.body, routed_lanes["lane_id"].tolist(), offline)
    unroutable = routed_lanes.loc[routed_lanes["num_legs"] == 0, "lane_id"]
    assert prices.set_index("lane_id").loc[unroutable, "needs_price"].all()


@pytest.mark.parametrize(
    ("kind", "intent"),
    [("Accept", "accepted"), ("Request changes", "changes_requested"), ("Decline", "declined")],
)
def test_reply_classification_fallback(offline, kind, intent):
    reply = emails.mock_customer_reply(kind, "Maya")
    assert emails.classify_customer_reply(reply, offline).intent == intent


def test_shipper_rfp_upload_needs_no_transit_sheet(tmp_path):
    rfp_only = tmp_path / "rfp_only.xlsx"
    shipper_sheet = pd.read_excel(config.MOCK_RFP_FILE, sheet_name=config.RFP_SHEET)
    shipper_sheet.to_excel(rfp_only, sheet_name=config.RFP_SHEET, index=False)

    assert len(data_loader.load_rfp(rfp_only)) == len(shipper_sheet)

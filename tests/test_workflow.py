"""Human-in-the-loop edits applied by rfp_app.workflow."""

import pandas as pd

from rfp_app.core.agent_log import AgentLog
from rfp_app.pipeline import workflow

FRA_MEX = 5  # compliant route takes 29 days; the fastest (7 days) drops both services


def _analysed(rfp, transit, offline):
    return workflow.analyse_rfp(rfp.head(10), transit, offline)


def test_analysis_excludes_unroutable_lanes_by_default(rfp, transit, offline):
    lanes = _analysed(rfp, transit, offline)
    assert not lanes.loc[lanes["num_legs"] == 0, "include"].any()
    assert lanes.loc[lanes["num_legs"] > 0, "include"].all()


def test_fastest_override_swaps_route_and_legs(rfp, transit, offline):
    lanes = _analysed(rfp, transit, offline)
    lanes.loc[lanes["lane_id"] == FRA_MEX, "use_fastest"] = True

    lane = workflow.apply_fastest_overrides(lanes).set_index("lane_id").loc[FRA_MEX]

    assert lane["route"] == "FRA → CDG → MEX"
    assert [leg["from"] for leg in lane["legs"]] == ["FRA", "CDG"]
    assert lane["within_deadline"]
    assert lane["unfulfilled_requirements"] == ["Dangerous goods", "Oversized cargo"]
    assert lane["override_note"] == workflow.FASTEST_OVERRIDE_NOTE


def test_requirement_edit_is_detected_and_replanned(rfp, transit, offline):
    lanes = _analysed(rfp, transit, offline)
    edited = lanes[["lane_id", "include", "use_fastest", "requested_reqs"]].copy()
    edited.at[1, "requested_reqs"] = ["Dangerous goods", "Temperature controlled (2-8 C)"]

    assert workflow.changed_requirement_ids(lanes, edited) == [2]
    replanned = workflow.replan(workflow.apply_lane_edits(lanes, edited), transit, AgentLog())
    lane = replanned.set_index("lane_id").loc[2]
    assert lane["unfulfilled_requirements"] == ["Temperature controlled (2-8 C)"]


def test_hand_typed_prices_are_marked_human():
    lanes = pd.DataFrame(
        {
            "lane_id": [1, 2],
            "include": [True, True],
            "price_per_ton": [1000.0, None],
            "price_source": ["LLM", "Regex"],
        }
    )
    edited = lanes[["lane_id", "include", "price_per_ton"]].assign(price_per_ton=[1000.0, 1500.0])

    result = workflow.apply_price_edits(lanes, edited).set_index("lane_id")

    assert result.at[2, "price_per_ton"] == 1500.0
    assert result.at[2, "price_source"] == "Human"
    assert result.at[1, "price_source"] == "LLM"


def test_dominant_contact_ignores_unsigned_emails():
    lanes = pd.DataFrame({"shipper_contact": ["", "Maya", "Maya", "Leo"]})
    assert workflow.dominant_contact(lanes) == "Maya"

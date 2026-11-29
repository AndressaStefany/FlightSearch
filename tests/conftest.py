"""Shared fixtures: the challenge workbook (skipped if absent), offline context and a fake LLM."""

from pathlib import Path

import pandas as pd
import pytest

from rfp_app.adapters import data_loader
from rfp_app.agents import extraction, routing
from rfp_app.core import config
from rfp_app.core.agent_log import AgentLog
from rfp_app.core.context import AgentContext


class FakeLLM:
    """LLM double that answers every request with a fixed payload."""

    def __init__(self, payload: dict):
        self.payload = payload

    def generate(self, request, _log):
        return request.schema.model_validate(self.payload)


def _require(path: Path) -> Path:
    """The challenge workbook is confidential and not versioned: skip, don't fail, without it."""
    if not path.exists():
        pytest.skip(f"challenge workbook not found at {path} (see the README)")
    return path


@pytest.fixture(scope="session")
def workbook() -> Path:
    return _require(config.MOCK_RFP_FILE)


@pytest.fixture(scope="session")
def rfp(workbook) -> pd.DataFrame:
    return data_loader.load_rfp(workbook)


@pytest.fixture(scope="session")
def transit() -> pd.DataFrame:
    return data_loader.load_transit(_require(config.TRANSIT_FILE))


@pytest.fixture(scope="session")
def services(transit) -> list[str]:
    return data_loader.valid_services(transit)


@pytest.fixture
def offline() -> AgentContext:
    return AgentContext()


@pytest.fixture
def routed_lanes(rfp, transit, services) -> pd.DataFrame:
    ctx = AgentContext()
    lanes = rfp.merge(extraction.extract_requirements(rfp, services, ctx), on="lane_id")
    return lanes.merge(routing.plan_all_routes(lanes, transit, AgentLog()), on="lane_id")


@pytest.fixture
def toy_network() -> routing.RouteNetwork:
    """AAA→BBB→CCC (4d, fragile) vs AAA→CCC direct (10d, dangerous goods only)."""
    return routing.RouteNetwork(
        pd.DataFrame(
            {
                "origin": ["AAA", "BBB", "AAA", "AAA"],
                "destination": ["BBB", "CCC", "CCC", "DDD"],
                "transit_days": [2.0, 2.0, 10.0, 1.0],
                "capabilities": [
                    ["Fragile handling"],
                    ["Fragile handling"],
                    ["Dangerous goods"],
                    [],
                ],
            }
        )
    )

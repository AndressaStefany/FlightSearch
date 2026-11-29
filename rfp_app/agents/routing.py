"""Agent 2 - Route planning on the operated flight network.

Airports are nodes, flights are edges weighted by transit days. A requirement is
fulfilled only if **every leg** offers it (a cold chain broken at a connection is
useless). For each lane we search the largest subset of requested services that
still has a path, preferring on-time and then faster routes; the fastest route
ignoring requirements is kept as an alternative for the human reviewer.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations
from typing import NamedTuple

import networkx as nx
import pandas as pd

from ..core.agent_log import AgentLog, AgentLogger

AGENT = "Routing Agent"
ROUTE_SEPARATOR = " → "
SUBGRAPH_CACHE_SIZE = 64


class Route(NamedTuple):
    path: list[str]
    days: float


@dataclass(frozen=True)
class LaneRequest:
    origin: str
    destination: str
    max_days: float
    requested: tuple[str, ...]

    @classmethod
    def from_row(cls, row) -> LaneRequest:
        return cls(row.origin, row.destination, row.max_days, tuple(row.requested_reqs))


class RouteNetwork:
    """Flight network with cached, capability-filtered sub-graphs."""

    def __init__(self, df_transit: pd.DataFrame):
        self.full = nx.DiGraph()
        for leg in df_transit.sort_values("transit_days", ascending=False).itertuples():
            # Sorted slowest-first so the fastest duplicate O-D leg is written last and wins
            self.full.add_edge(
                leg.origin,
                leg.destination,
                weight=leg.transit_days,
                services=frozenset(leg.capabilities),
            )
        self._subgraph = lru_cache(maxsize=SUBGRAPH_CACHE_SIZE)(self._build_subgraph)

    def shortest(
        self, origin: str, destination: str, required: frozenset = frozenset()
    ) -> Route | None:
        try:
            days, path = nx.single_source_dijkstra(
                self._subgraph(required), origin, destination, weight="weight"
            )
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return None
        return Route(path, float(days))

    def leg_details(self, path: list[str]) -> list[dict]:
        return [
            {
                "from": u,
                "to": v,
                "days": self.full[u][v]["weight"],
                "services": sorted(self.full[u][v]["services"]),
            }
            for u, v in zip(path[:-1], path[1:], strict=False)
        ]

    def _build_subgraph(self, required: frozenset) -> nx.DiGraph:
        edges = [
            (u, v) for u, v, data in self.full.edges(data=True) if required <= data["services"]
        ]
        return self.full.edge_subgraph(edges)


def plan_all_routes(lanes: pd.DataFrame, df_transit: pd.DataFrame, log: AgentLog) -> pd.DataFrame:
    """``lanes`` needs lane_id, origin, destination, max_days, requested_reqs."""
    logger = log.agent(AGENT)
    logger.start(f"Planning routes for {len(lanes)} lanes")
    network = RouteNetwork(df_transit)
    logger.tool(
        "Built flight network graph",
        f"{network.full.number_of_nodes()} airports, {network.full.number_of_edges()} flight legs",
    )
    routes = pd.DataFrame(
        [
            {"lane_id": lane.lane_id, **plan_route(network, LaneRequest.from_row(lane))}
            for lane in lanes.itertuples()
        ]
    )
    _log_summary(logger, routes)
    return routes


def _log_summary(logger: AgentLogger, routes: pd.DataFrame) -> None:
    flagged = int(routes["requires_human_review"].sum())
    connecting = int((routes["num_legs"] > 1).sum())
    logger.tool(f"Dijkstra search complete: {connecting} lanes need connecting flights")
    logger.emit(
        "warning" if flagged else "success",
        f"Routing done: {len(routes) - flagged} lanes fully compliant, {flagged} need human review",
    )


def plan_route(network: RouteNetwork, lane: LaneRequest) -> dict:
    """Best route for one lane plus a fulfilment diagnostic."""
    best = _best_route(network, lane)
    if best is None:
        return _no_route(lane)
    result = {
        **route_fields(network.leg_details(best.path), lane),
        **_fastest_alternative(network, lane, best.days),
    }
    reasons = _review_reasons(result, lane.max_days)
    return {**result, "requires_human_review": bool(reasons), "routing_note": "; ".join(reasons)}


def route_fields(legs: list[dict], lane: LaneRequest) -> dict:
    """Route columns derived from a list of legs (also used for human overrides)."""
    path = [legs[0]["from"], *(leg["to"] for leg in legs)]
    days = float(sum(leg["days"] for leg in legs))
    fulfilled = [r for r in lane.requested if all(r in leg["services"] for leg in legs)]
    return {
        "route": ROUTE_SEPARATOR.join(path),
        "path": path,
        "legs": legs,
        "num_legs": len(legs),
        "total_days": days,
        "within_deadline": days <= lane.max_days,
        "fulfilled_requirements": fulfilled,
        "unfulfilled_requirements": [r for r in lane.requested if r not in fulfilled],
    }


def _best_route(network: RouteNetwork, lane: LaneRequest) -> Route | None:
    # Larger requirement subsets always win, so stop at the first size that has any path.
    for size in range(len(lane.requested), -1, -1):
        found = [
            route
            for subset in combinations(lane.requested, size)
            if (route := network.shortest(lane.origin, lane.destination, frozenset(subset)))
        ]
        if found:
            return max(found, key=lambda route: (route.days <= lane.max_days, -route.days))
    return None


def _fastest_alternative(network: RouteNetwork, lane: LaneRequest, chosen_days: float) -> dict:
    fastest = network.shortest(lane.origin, lane.destination)
    if fastest is None or fastest.days >= chosen_days:
        return _empty_alternative()
    fields = route_fields(network.leg_details(fastest.path), lane)
    return {
        "alt_route": fields["route"],
        "alt_days": fields["total_days"],
        "alt_legs": fields["legs"],
        "alt_fulfilled": fields["fulfilled_requirements"],
        "alt_unfulfilled": fields["unfulfilled_requirements"],
    }


def _review_reasons(result: dict, max_days: float) -> list[str]:
    reasons = []
    if result["unfulfilled_requirements"]:
        reasons.append(
            f"Cannot fulfil on every leg: {', '.join(result['unfulfilled_requirements'])}"
        )
    if not result["within_deadline"]:
        reasons.append(f"Transit {result['total_days']:g}d exceeds max {max_days:g}d")
        if result["alt_route"]:
            reasons.append(f"Faster option: {result['alt_route']} ({result['alt_days']:g}d)")
    return reasons


def _empty_alternative() -> dict:
    return {
        "alt_route": "",
        "alt_days": None,
        "alt_legs": [],
        "alt_fulfilled": [],
        "alt_unfulfilled": [],
    }


def _no_route(lane: LaneRequest) -> dict:
    return {
        "route": "No route available",
        "path": [],
        "legs": [],
        "num_legs": 0,
        "total_days": None,
        "within_deadline": False,
        "fulfilled_requirements": [],
        "unfulfilled_requirements": list(lane.requested),
        **_empty_alternative(),
        "requires_human_review": True,
        "routing_note": f"No flight path from {lane.origin} to {lane.destination} in the network",
    }

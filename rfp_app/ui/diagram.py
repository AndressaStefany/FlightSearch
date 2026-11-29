"""Graphviz (DOT) diagrams rendered inside the Streamlit app.

* :func:`pipeline_dot` - the end-to-end solution pipeline, coloured by progress.
* :func:`route_dot` - the legs of one lane's route, highlighting legs that
  cannot provide a requested service.
"""

from __future__ import annotations

from typing import NamedTuple


class PipelineNode(NamedTuple):
    stage: int
    node_id: str
    label: str
    actor: str  # "ai" | "human" | "system" | "external"


NODE_SPECS = [
    (0, "ingest", "0. Ingest RFP + Transit Table\n(data_loader)", "system"),
    (0, "extract", "1. Extraction Agent\nemail → requirements (LLM + rules)", "ai"),
    (0, "route", "2. Routing Agent\nDijkstra on flight network", "ai"),
    (1, "review1", "Human checkpoint #1\nreview requirements & routes", "human"),
    (2, "pricereq", "3. Pricing Agent\ndraft pricing request e-mail", "ai"),
    (2, "send1", "Human checkpoint #2\napprove & send to Pricing", "human"),
    (3, "pricing", "Pricing team (simulated)\nunstructured reply", "external"),
    (3, "parse", "4. Pricing Agent\nparse reply → USD/ton", "ai"),
    (3, "review2", "Human checkpoint #3\nreview / fill prices", "human"),
    (4, "quote", "5. Comms Agent\ncompose quote e-mail", "ai"),
    (4, "send2", "Human checkpoint #4\napprove & send quote", "human"),
    (5, "customer", "Shipper reply\n(simulated or pasted)", "external"),
    (5, "classify", "6. Comms Agent\nclassify intent", "ai"),
    (5, "confirm", "Human checkpoint #5\nconfirm outcome", "human"),
    (6, "kickoff", "Schedule kick-off\n(.ics invite)", "system"),
    (6, "db", "Log proposal\n(SQLite)", "system"),
]
PIPELINE_NODES = [PipelineNode(*spec) for spec in NODE_SPECS]
FINAL_STAGE = max(node.stage for node in PIPELINE_NODES)  # reaching it completes the pipeline
MAIN_FLOW = [
    "ingest", "extract", "route", "review1", "pricereq", "send1", "pricing",
    "parse", "review2", "quote", "send2", "customer", "classify", "confirm",
]  # fmt: skip
OUTCOME_BRANCHES = [  # (from, to, label) - drawn dashed
    ("confirm", "kickoff", "accepted"),
    ("confirm", "db", "accepted"),
    ("confirm", "review2", "changes requested"),
]
SHAPES = {"ai": "box", "human": "hexagon", "system": "cylinder", "external": "note"}
ACTOR_FILLS = {"ai": "#DCEBFF", "human": "#FFE3B8", "system": "#E5E7EB", "external": "#F3E8FF"}
DONE_FILL, CURRENT_FILL, PENDING_FILL = "#C8F0D2", "#FFD27A", "#F1F1F1"
OK_LEG_COLOR, MISSING_SERVICE_COLOR = "#2E8B57", "#D33F49"
FONT = 'fontname="Helvetica"'
PIPELINE_STYLE = (
    f'rankdir=TB; bgcolor="transparent"; node [style="filled,rounded", {FONT}, fontsize=10];'
    f" edge [{FONT}, fontsize=9];"
)
ROUTE_STYLE = (
    'rankdir=LR; bgcolor="transparent"; '
    f'node [shape=circle, style=filled, fillcolor="#DCEBFF", {FONT}];'
)


def pipeline_dot(current_stage: int | None = None) -> str:
    """Pipeline diagram coloured by progress, or by actor type when no stage is given."""
    nodes = [_pipeline_node(node, current_stage) for node in PIPELINE_NODES]
    flow = [
        f"{source} -> {target};" for source, target in zip(MAIN_FLOW, MAIN_FLOW[1:], strict=False)
    ]
    branches = [
        f'{source} -> {target} [label="{label}", style=dashed];'
        for source, target, label in OUTCOME_BRANCHES
    ]
    return "\n".join(["digraph G {", PIPELINE_STYLE, *nodes, *flow, *branches, "}"])


def _pipeline_node(node: PipelineNode, current_stage: int | None) -> str:
    fill = _fill(node, current_stage)
    return f'{node.node_id} [label="{node.label}", shape={SHAPES[node.actor]}, fillcolor="{fill}"];'


def _fill(node: PipelineNode, current_stage: int | None) -> str:
    if current_stage is None:
        return ACTOR_FILLS[node.actor]
    if node.stage < current_stage or current_stage == FINAL_STAGE:
        return DONE_FILL
    return CURRENT_FILL if node.stage == current_stage else PENDING_FILL


def route_dot(legs: list[dict], requested: list[str]) -> str:
    """One lane's legs; legs missing a requested service are drawn in red."""
    edges = [_leg_edge(leg, [r for r in requested if r not in leg["services"]]) for leg in legs]
    return "\n".join(["digraph R {", ROUTE_STYLE, *edges, "}"])


def _leg_edge(leg: dict, missing: list[str]) -> str:
    color = MISSING_SERVICE_COLOR if missing else OK_LEG_COLOR
    label = f"{leg['days']:g}d" + ("\\nmissing: " + ", ".join(missing) if missing else "")
    style = (
        f'label="{label}", color="{color}", fontcolor="{color}", fontname="Helvetica", fontsize=9'
    )
    return f'"{leg["from"]}" -> "{leg["to"]}" [{style}];'

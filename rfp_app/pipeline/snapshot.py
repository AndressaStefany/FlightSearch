"""Process snapshots: the state of one RFP process as JSON, so it can be saved and resumed.

Pure functions (no Streamlit, no SQL): the UI hands over a dict of session values
and gets the same values back. JSON rather than pickle keeps the stored state
readable and never executes code when a process is loaded.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict
from io import StringIO
from typing import Any, NamedTuple

import pandas as pd

from ..agents.emails import ReplyClassification
from ..core.agent_log import AgentEvent
from ..core.models import Email, Meeting


class Codec(NamedTuple):
    to_json: Callable[[Any], Any]
    from_json: Callable[[Any], Any]


def _same(value: Any) -> Any:
    return value


PLAIN = Codec(_same, _same)  # str, int, float, bool
EMAIL = Codec(asdict, lambda fields: Email(**fields))
CODECS: dict[str, Codec] = {
    "lanes": Codec(
        lambda lanes: lanes.to_json(orient="table", index=False),  # "table" keeps the dtypes
        lambda text: pd.read_json(StringIO(text), orient="table"),
    ),
    "pricing_request": EMAIL,
    "pricing_reply": EMAIL,
    "quote": EMAIL,
    "classification": Codec(ReplyClassification.model_dump, ReplyClassification.model_validate),
    "meeting": Codec(asdict, lambda fields: Meeting(**fields)),
    "events": Codec(
        lambda events: [asdict(event) for event in events],
        lambda rows: [AgentEvent(**row) for row in rows],
    ),
}


def encode(state: dict[str, Any]) -> str:
    return json.dumps(
        {key: None if value is None else _codec(key).to_json(value) for key, value in state.items()}
    )


def decode(text: str) -> dict[str, Any]:
    return {
        key: None if value is None else _codec(key).from_json(value)
        for key, value in json.loads(text).items()
    }


def _codec(key: str) -> Codec:
    return CODECS.get(key, PLAIN)

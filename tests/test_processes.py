"""Saving and resuming RFP processes: JSON snapshots and the processes table."""

import pandas as pd
import pytest

from rfp_app.adapters.database import Database
from rfp_app.agents.emails import ReplyClassification
from rfp_app.core.agent_log import AgentEvent
from rfp_app.core.models import Email, Meeting, ProcessRecord
from rfp_app.pipeline import snapshot, workflow

QUOTE = Email("rfp@carrier.test", "shipper@test", "Quote", "Dear shipper,\n...")
DONE_STAGE = 6


@pytest.fixture
def db(tmp_path) -> Database:
    return Database(tmp_path / "test.db")


def test_snapshot_round_trips_every_kind_of_session_value(rfp, transit, offline):
    state = {
        "stage": 4,
        "lanes": workflow.analyse_rfp(rfp.head(5), transit, offline),
        "quote": QUOTE,
        "pricing_reply": None,
        "classification": ReplyClassification(intent="accepted", summary="Go ahead."),
        "meeting": Meeting(1, "Kick-off", "2026-11-30T10:00", "2026-11-30T11:00", "a, b", "-"),
        "events": [AgentEvent("Routing Agent", "success", "Routes planned", "18 lanes")],
        "rfp_name": "RFP 2026",
    }

    restored = snapshot.decode(snapshot.encode(state))

    pd.testing.assert_frame_equal(restored.pop("lanes"), state.pop("lanes"))
    assert restored == state


def test_saving_twice_updates_the_same_process(db):
    process_id = db.save_process(ProcessRecord(None, "RFP A", 1, "{}", b"xlsx-bytes"))
    db.save_process(ProcessRecord(process_id, "RFP A", 3, '{"stage": 3}', b"xlsx-bytes"))

    assert db.load_process(process_id) == ProcessRecord(
        process_id, "RFP A", 3, '{"stage": 3}', b"xlsx-bytes"
    )
    assert len(db.list_processes(before_stage=DONE_STAGE)) == 1


def test_open_processes_exclude_finished_ones_newest_first(db):
    first = db.save_process(ProcessRecord(None, "RFP A", 2, "{}"))
    db.save_process(ProcessRecord(None, "RFP B", DONE_STAGE, "{}"))
    third = db.save_process(ProcessRecord(None, "RFP C", 1, "{}"))

    assert [p.id for p in db.list_processes(before_stage=DONE_STAGE)] == [third, first]


def test_loading_an_unknown_process_is_an_error(db):
    with pytest.raises(ValueError, match="No saved process"):
        db.load_process(42)


def test_browsing_processes_hides_the_snapshot_and_workbook(db):
    db.save_process(ProcessRecord(None, "RFP A", 2, '{"big": "json"}', b"xlsx-bytes"))

    rows = db.read_table("processes")

    assert list(rows.columns) == ["id", "rfp_name", "stage", "created_at", "updated_at"]

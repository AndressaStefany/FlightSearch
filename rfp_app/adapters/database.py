"""SQLite persistence layer.

Tables
------
proposals       one row per proposal sent (status, totals, quote e-mail)
proposal_lanes  one row per lane of a proposal (route, requirements, price)
meetings        kick-off meetings scheduled after acceptance
emails          every e-mail sent/received by the app (mock mailbox)
agent_events    audit trail of the agent orchestration log
processes       RFP processes in progress, saved at every stage so they can be resumed
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

import pandas as pd

from ..agents.pricing import total_value
from ..core import config
from ..core.agent_log import AgentEvent
from ..core.models import Email, Meeting, ProcessRecord, ProcessSummary, Proposal

SCHEMA = """
CREATE TABLE IF NOT EXISTS proposals (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    rfp_name         TEXT NOT NULL,
    shipper_name     TEXT,
    shipper_email    TEXT,
    status           TEXT NOT NULL,            -- ACCEPTED | DECLINED
    num_lanes        INTEGER,
    total_tons       REAL,
    total_value_usd  REAL,
    quote_subject    TEXT,
    quote_body       TEXT,
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS proposal_lanes (
    id                        INTEGER PRIMARY KEY AUTOINCREMENT,
    proposal_id               INTEGER NOT NULL REFERENCES proposals(id),
    lane_id                   INTEGER,
    origin                    TEXT,
    destination               TEXT,
    tons                      REAL,
    max_days                  REAL,
    route                     TEXT,
    total_days                REAL,
    within_deadline           INTEGER,
    requested_requirements    TEXT,  -- JSON list
    fulfilled_requirements    TEXT,  -- JSON list
    unfulfilled_requirements  TEXT,  -- JSON list
    price_per_ton_usd         REAL,
    lane_value_usd            REAL
);
CREATE TABLE IF NOT EXISTS meetings (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    proposal_id  INTEGER REFERENCES proposals(id),
    title        TEXT,
    start        TEXT,
    end          TEXT,
    attendees    TEXT,
    agenda       TEXT,
    created_at   TEXT
);
CREATE TABLE IF NOT EXISTS emails (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    direction    TEXT,   -- OUTBOUND | INBOUND
    sender       TEXT,
    recipient    TEXT,
    subject      TEXT,
    body         TEXT,
    rfp_name     TEXT,
    created_at   TEXT
);
CREATE TABLE IF NOT EXISTS agent_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    agent      TEXT,
    kind       TEXT,
    message    TEXT,
    detail     TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS processes (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    rfp_name     TEXT,
    stage        INTEGER NOT NULL,
    state        TEXT NOT NULL,   -- JSON snapshot of the session (rfp_app.snapshot)
    source_file  BLOB,            -- shipper RFP workbook (uploaded or mock)
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);
"""

TABLES = ["processes", "proposals", "proposal_lanes", "meetings", "emails", "agent_events"]
# Columns shown when browsing a table; the processes JSON snapshot and workbook are left out.
BROWSE_COLUMNS = {"processes": "id, rfp_name, stage, created_at, updated_at"}


class Database:
    def __init__(self, path: str | Path = config.DB_PATH):
        self.path = str(path)
        with self._connect() as con:
            con.executescript(SCHEMA)

    def log_email(self, email: Email, direction: str, rfp_name: str) -> None:
        row = {**asdict(email), "direction": direction, "rfp_name": rfp_name, "created_at": _now()}
        with self._connect() as con:
            _insert(con, "emails", row)

    def log_event(self, event: AgentEvent) -> None:
        row = {"agent": event.agent, "kind": event.kind, "message": event.message}
        with self._connect() as con:
            _insert(con, "agent_events", {**row, "detail": event.detail, "created_at": _now()})

    def save_proposal(self, proposal: Proposal) -> int:
        """Insert a proposal and its lanes; returns the proposal id."""
        with self._connect() as con:
            proposal_id = _insert(con, "proposals", _proposal_row(proposal))
            for lane in proposal.lanes.itertuples():
                _insert(con, "proposal_lanes", _lane_row(proposal_id, lane))
        return proposal_id

    def save_meeting(self, meeting: Meeting) -> None:
        with self._connect() as con:
            _insert(con, "meetings", {**asdict(meeting), "created_at": _now()})

    def save_process(self, process: ProcessRecord) -> int:
        """Insert a new process (``id`` None) or overwrite an existing one; returns its id."""
        row = {
            "rfp_name": process.rfp_name,
            "stage": process.stage,
            "state": process.state,
            "source_file": process.source_file,
            "updated_at": _now(),
        }
        with self._connect() as con:
            if process.id is None:
                return _insert(con, "processes", {**row, "created_at": _now()})
            assignments = ", ".join(f"{column} = ?" for column in row)
            con.execute(
                f"UPDATE processes SET {assignments} WHERE id = ?", (*row.values(), process.id)
            )
        return process.id

    def load_process(self, process_id: int) -> ProcessRecord:
        with self._connect() as con:
            row = con.execute(
                "SELECT id, rfp_name, stage, state, source_file FROM processes WHERE id = ?",
                (process_id,),
            ).fetchone()
        if row is None:
            raise ValueError(f"No saved process with id {process_id}")
        return ProcessRecord(*row)

    def list_processes(self, before_stage: int) -> list[ProcessSummary]:
        """Processes not yet past ``before_stage``, most recently updated first."""
        with self._connect() as con:
            rows = con.execute(
                "SELECT id, rfp_name, stage FROM processes WHERE stage < ? "
                "ORDER BY updated_at DESC, id DESC",
                (before_stage,),
            ).fetchall()
        return [ProcessSummary(*row) for row in rows]

    def read_table(self, table: str) -> pd.DataFrame:
        if table not in TABLES:
            raise ValueError(f"Unknown table '{table}', expected one of {TABLES}")
        with self._connect() as con:
            columns = BROWSE_COLUMNS.get(table, "*")
            return pd.read_sql_query(f"SELECT {columns} FROM {table} ORDER BY id DESC", con)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        con = sqlite3.connect(self.path)
        try:
            yield con
            con.commit()
        finally:
            con.close()


def _insert(con: sqlite3.Connection, table: str, row: dict) -> int:
    """Insert one row (column -> value) into a known table; returns its id."""
    columns = ", ".join(row)
    placeholders = ", ".join("?" * len(row))
    cursor = con.execute(
        f"INSERT INTO {table} ({columns}) VALUES ({placeholders})", tuple(row.values())
    )
    return cursor.lastrowid


def _proposal_row(proposal: Proposal) -> dict:
    rfp, lanes, quote = proposal.rfp, proposal.lanes, proposal.quote
    return {
        "rfp_name": rfp.name,
        "shipper_name": rfp.shipper_name,
        "shipper_email": rfp.shipper_email,
        "status": proposal.status,
        "num_lanes": len(lanes),
        "total_tons": float(lanes["tons"].sum()),
        "total_value_usd": total_value(lanes),
        "quote_subject": quote.subject,
        "quote_body": quote.body,
        "created_at": _now(),
        "updated_at": _now(),
    }


def _lane_row(proposal_id: int, lane) -> dict:
    price = _optional_float(lane.price_per_ton)
    return {
        "proposal_id": proposal_id,
        "lane_id": int(lane.lane_id),
        "origin": lane.origin,
        "destination": lane.destination,
        "tons": float(lane.tons),
        "max_days": float(lane.max_days),
        "route": lane.route,
        "total_days": _optional_float(lane.total_days),
        "within_deadline": int(bool(lane.within_deadline)),
        "requested_requirements": json.dumps(list(lane.requested_reqs)),
        "fulfilled_requirements": json.dumps(list(lane.fulfilled_requirements)),
        "unfulfilled_requirements": json.dumps(list(lane.unfulfilled_requirements)),
        "price_per_ton_usd": price,
        "lane_value_usd": price * lane.tons if price is not None else None,
    }


def _optional_float(value) -> float | None:
    return None if pd.isna(value) else float(value)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")

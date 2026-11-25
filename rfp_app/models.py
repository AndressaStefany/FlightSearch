"""Domain value objects shared by the agents, the database and the UI."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class RfpInfo:
    name: str
    shipper_name: str
    shipper_email: str


@dataclass(frozen=True)
class Email:
    sender: str
    recipient: str
    subject: str
    body: str


@dataclass(frozen=True)
class Proposal:
    rfp: RfpInfo
    lanes: pd.DataFrame
    quote: Email
    status: str  # ACCEPTED | DECLINED


@dataclass(frozen=True)
class Meeting:
    proposal_id: int
    title: str
    start: str  # ISO-8601, minute precision
    end: str
    attendees: str
    agenda: str

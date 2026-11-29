"""Kick-off meeting scheduling (mock calendar) and .ics invite generation."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from ..core import config
from ..core.models import Email, Meeting, RfpInfo

ICS_TIME_FORMAT = "%Y%m%dT%H%M%S"
FRIDAY = 4
AGENDA = (
    "1) Confirm lanes & routing  2) Special-handling SOPs  3) Booking process  "
    "4) First shipment dates"
)


def next_business_slot(after: datetime) -> datetime:
    """Kick-off hour, ``KICKOFF_BUSINESS_DAYS_AHEAD`` working days after ``after``."""
    day = after.replace(hour=config.KICKOFF_HOUR, minute=0, second=0, microsecond=0)
    business_days = 0
    while business_days < config.KICKOFF_BUSINESS_DAYS_AHEAD:
        day += timedelta(days=1)
        business_days += day.weekday() <= FRIDAY
    return day


def build_kickoff_meeting(proposal_id: int, rfp: RfpInfo, start: datetime) -> Meeting:
    end = start + timedelta(minutes=config.KICKOFF_DURATION_MIN)
    return Meeting(
        proposal_id=proposal_id,
        title=f"Kick-off: {rfp.name} ({rfp.shipper_name or 'Shipper'} × {config.COMPANY_NAME})",
        start=start.isoformat(timespec="minutes"),
        end=end.isoformat(timespec="minutes"),
        attendees=", ".join([rfp.shipper_email, config.RFP_TEAM_EMAIL, config.PRICING_TEAM_EMAIL]),
        agenda=AGENDA,
    )


def invitation_email(meeting: Meeting) -> Email:
    body = f"{meeting.title}\n{meeting.start} → {meeting.end}\n\nAgenda: {meeting.agenda}"
    return Email(config.RFP_TEAM_EMAIL, meeting.attendees, f"Invitation: {meeting.title}", body)


def to_ics(meeting: Meeting) -> str:
    attendees = "\n".join(f"ATTENDEE:mailto:{a.strip()}" for a in meeting.attendees.split(","))
    return (
        "BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:-//RFP Automation//EN\nBEGIN:VEVENT\n"
        f"UID:{uuid.uuid4()}\nDTSTAMP:{datetime.now().strftime(ICS_TIME_FORMAT)}\n"
        f"DTSTART:{_ics_time(meeting.start)}\nDTEND:{_ics_time(meeting.end)}\n"
        f"SUMMARY:{meeting.title}\nDESCRIPTION:{meeting.agenda}\n"
        f"ORGANIZER:mailto:{config.RFP_TEAM_EMAIL}\n{attendees}\n"
        "END:VEVENT\nEND:VCALENDAR\n"
    )


def _ics_time(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime(ICS_TIME_FORMAT)

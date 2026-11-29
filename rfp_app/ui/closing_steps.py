"""Steps 5-6: send the quote, read the shipper's reply, schedule kick-off & log to DB."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime

import streamlit as st

from ..adapters import scheduling
from ..agents import emails
from ..core import config
from ..core.context import AgentContext
from ..core.models import Email, Proposal
from ..pipeline import workflow
from .state import Stage, editor_key, get_db, goto, is_active, orchestrator, rfp_info, send_email
from .widgets import action_button, email_editor, human_checkpoint, step_expander

REPLY_HEIGHT = 160
OUTCOMES = ["accepted", "changes_requested", "declined"]


# ---- Step 5 ---------------------------------------------------------------- #
def step_quote() -> None:
    active = is_active(Stage.QUOTE)
    with step_expander(Stage.QUOTE, "Send the quote to the shipper"):
        if active:
            human_checkpoint("Final check before the proposal leaves the building. Edit freely.")
        body = email_editor(st.session_state.quote, Stage.QUOTE, "quote")
        if active and action_button("📤 Send quote to shipper", "send_quote", type="primary"):
            quote = replace(st.session_state.quote, body=body)
            st.session_state.quote = quote
            send_email(quote)
            st.session_state.log.agent("Mail Service").tool(
                f"Quote e-mailed to {quote.recipient}", quote.subject
            )
            orchestrator().human("Waiting for the shipper's reply")
            goto(Stage.CUSTOMER_REPLY)
            st.rerun()


# ---- Step 6 ---------------------------------------------------------------- #
def step_customer_reply(ctx: AgentContext) -> None:
    active = is_active(Stage.CUSTOMER_REPLY)
    with step_expander(Stage.CUSTOMER_REPLY, "Shipper reply → kick-off & DB logging"):
        if active:
            human_checkpoint("Paste the shipper's real reply, or simulate one for the demo.")
            _simulated_reply_picker()
        text = st.text_area(
            "Shipper reply",
            st.session_state.customer_reply,
            height=REPLY_HEIGHT,
            disabled=not active,
            key=editor_key("customer_reply"),
        )
        if active and _classify_button(text):
            _classify_reply(text, ctx)
        if active and st.session_state.classification:
            _confirm_outcome()


def _classify_button(text: str) -> bool:
    """Disabled once this exact reply is classified; editing the reply enables it again."""
    ss = st.session_state
    already_classified = ss.classification is not None and text == ss.customer_reply
    return action_button(
        "🧠 Read & classify reply",
        "classify_reply",
        disabled=already_classified or not text.strip(),
    )


def _simulated_reply_picker() -> None:
    kind = st.segmented_control("Simulate reply", list(emails.MOCK_REPLIES), default=None)
    if kind and st.button(f"✉️ Generate '{kind}' reply"):
        st.session_state.customer_reply = emails.mock_customer_reply(kind, rfp_info().shipper_name)
        st.session_state.editor_version += 1
        st.rerun()


def _classify_reply(text: str, ctx: AgentContext) -> None:
    st.session_state.customer_reply = text
    rfp = rfp_info()
    send_email(
        Email(
            rfp.shipper_email, config.RFP_TEAM_EMAIL, f"RE: {st.session_state.quote.subject}", text
        ),
        "INBOUND",
    )
    with st.spinner("Customer Comms agent is reading the shipper's reply…"):
        st.session_state.classification = emails.classify_customer_reply(text, ctx)
    st.rerun()


def _confirm_outcome() -> None:
    classification = st.session_state.classification
    st.write(f"**AI classification:** `{classification.intent}` — {classification.summary}")
    suggested = OUTCOMES.index(classification.intent) if classification.intent in OUTCOMES else 0
    outcome = st.radio("🧑‍💼 Confirm outcome", OUTCOMES, index=suggested, horizontal=True)
    {
        "accepted": _accept_controls,
        "changes_requested": _revise_controls,
        "declined": _decline_controls,
    }[outcome]()


def _accept_controls() -> None:
    slot = scheduling.next_business_slot(datetime.now())
    date_col, time_col = st.columns(2)
    day = date_col.date_input("Kick-off date", slot.date())
    start_time = time_col.time_input("Kick-off time", slot.time())
    if action_button("📅 Schedule kick-off & log proposal to DB", "accept", type="primary"):
        _accept(datetime.combine(day, start_time))


def _accept(start: datetime) -> None:
    proposal_id = _save_proposal("ACCEPTED")
    meeting = scheduling.build_kickoff_meeting(proposal_id, rfp_info(), start)
    get_db().save_meeting(meeting)
    send_email(scheduling.invitation_email(meeting))
    st.session_state.log.agent("Scheduler").success(
        "Kick-off meeting scheduled", f"{meeting.start} with {meeting.attendees}"
    )
    st.session_state.meeting = meeting
    _finish(proposal_id, "accepted")


def _revise_controls() -> None:
    if action_button("↩️ Revise proposal (back to price review)", "revise", type="primary"):
        orchestrator().human("Shipper requested changes - returning to price review")
        st.session_state.classification = None
        st.session_state.customer_reply = ""
        goto(Stage.REVIEW_PRICES)
        st.rerun()


def _decline_controls() -> None:
    if action_button("🗂️ Close RFP as lost & log to DB", "decline", type="primary"):
        _finish(_save_proposal("DECLINED"), "declined")


def _save_proposal(status: str) -> int:
    lanes = workflow.included(st.session_state.lanes)
    proposal_id = get_db().save_proposal(
        Proposal(rfp_info(), lanes, st.session_state.quote, status)
    )
    st.session_state.log.agent("Database").tool(
        f"Proposal #{proposal_id} logged as {status} with {len(lanes)} lanes"
    )
    return proposal_id


def _finish(proposal_id: int, outcome: str) -> None:
    st.session_state.proposal_id = proposal_id
    st.session_state.outcome = outcome
    goto(Stage.DONE)
    st.rerun()


def step_done() -> None:
    st.divider()
    proposal_id = st.session_state.proposal_id
    if st.session_state.outcome != "accepted":
        st.info(f"Proposal #{proposal_id} closed as declined and logged to the database.")
        return
    meeting = st.session_state.meeting
    st.success(
        f"🎉 Proposal #{proposal_id} accepted, logged to the database and kick-off scheduled."
    )
    st.markdown(
        f"**{meeting.title}**  \n🗓️ {meeting.start} → {meeting.end}  \n"
        f"👥 {meeting.attendees}  \n📝 {meeting.agenda}"
    )
    st.download_button(
        "⬇️ Download calendar invite (.ics)",
        scheduling.to_ics(meeting),
        file_name=f"kickoff_proposal_{proposal_id}.ics",
        mime="text/calendar",
    )

"""Agent 1 - Requirement extraction.

Maps each free-text shipper email onto the services named in the Transit Table.
The LLM does the reading; a keyword extractor always runs too, as the offline
fallback and as a cross-check - when the two disagree the lane is flagged for a
human.
"""

from __future__ import annotations

import re

import pandas as pd
from pydantic import BaseModel, Field

from ..adapters.llm import StructuredRequest
from ..core import config
from ..core.context import AgentContext

AGENT = "Extraction Agent"

KEYWORD_PATTERNS: dict[str, list[str]] = {
    "Dangerous goods": [r"dangerous[\s-]*goods", r"\bhazmat\b", r"\bDG\b"],
    "Fragile handling": [r"fragile"],
    "High-value security": [r"high[\s-]*value", r"secure handling", r"security"],
    "Oversized cargo": [r"over[\s-]*sized?", r"outsized", r"oversize"],
    "Temperature controlled (2-8 C)": [
        r"2\s*-\s*8\s*°?\s*C",
        r"2 and 8 degrees",
        r"cold[\s-]*chain",
        r"refrigerat",
        r"temperature[\s-]*controlled",
    ],
}
SIGNATURE_PATTERN = re.compile(
    r"(?:Thanks|Thank you|Regards|Best|Cheers)[,!.]?\s+([A-Z][a-z]+)\s*$|\.\s+([A-Z][a-z]+)\s*$"
)


class LaneRequirements(BaseModel):
    lane_id: int = Field(description="The lane_id given in the input.")
    requested_requirements: list[str] = Field(
        description="Special services requested, using ONLY the official service names."
    )
    shipper_contact_name: str = Field(
        default="", description="Sender's first name, or empty string."
    )


class ExtractionBatch(BaseModel):
    lanes: list[LaneRequirements]


def extract_requirements(
    df_rfp: pd.DataFrame, services: list[str], ctx: AgentContext
) -> pd.DataFrame:
    """One row per lane: ``lane_id, requested_reqs, rule_reqs, shipper_contact,
    extraction_source, needs_review, extraction_note``."""
    logger = ctx.log.agent(AGENT)
    logger.start(f"Extracting requirements from {len(df_rfp)} shipper emails")
    llm_items = _extract_with_llm(df_rfp, services, ctx)
    lanes = pd.DataFrame(
        [_lane_record(row, services, llm_items.get(row.lane_id)) for row in df_rfp.itertuples()]
    )

    flagged = int(lanes["needs_review"].sum())
    by_llm = int((lanes["extraction_source"] == "LLM").sum())
    logger.emit(
        "warning" if flagged else "success",
        f"Extraction done: {by_llm} via LLM, {len(lanes) - by_llm} via rules, "
        f"{flagged} flagged for review",
    )
    return lanes


def keyword_extract(email: str, services: list[str]) -> list[str]:
    """Deterministic, keyword-based requirement extraction."""
    return [
        service
        for service in services
        if any(
            re.search(p, email, flags=re.IGNORECASE)
            for p in KEYWORD_PATTERNS.get(service, [re.escape(service)])
        )
    ]


def signature_name(email: str) -> str:
    match = SIGNATURE_PATTERN.search(email.strip())
    return next((group for group in match.groups() if group), "") if match else ""


def _extract_with_llm(
    df_rfp: pd.DataFrame, services: list[str], ctx: AgentContext
) -> dict[int, LaneRequirements]:
    results: dict[int, LaneRequirements] = {}
    rows = df_rfp[["lane_id", "raw_email"]].to_dict("records")
    for start in range(0, len(rows), config.LLM_BATCH_SIZE):
        batch = rows[start : start + config.LLM_BATCH_SIZE]
        parsed = ctx.llm.generate(_batch_request(batch, services), ctx.log)
        if parsed is None:
            break  # the remaining lanes use the keyword fallback
        results.update({item.lane_id: item for item in parsed.lanes})
        ctx.log.agent(AGENT).tool(
            f"Parsed lanes {batch[0]['lane_id']}-{batch[-1]['lane_id']} with LLM"
        )
    return results


def _batch_request(batch: list[dict], services: list[str]) -> StructuredRequest[ExtractionBatch]:
    system = (
        "You are an air-freight RFP analyst. For each lane, read the shipper email and list "
        "the special handling services the shipper requests. Map them ONLY to this official "
        f"list of services: {services}. If the shipper asks for standard / general cargo or no "
        "special services, return an empty list. Also return the sender's first name if signed."
    )
    prompt = "\n\n".join(f"lane_id={row['lane_id']}\nEMAIL: {row['raw_email']}" for row in batch)
    return StructuredRequest(AGENT, system, prompt, ExtractionBatch)


def _lane_record(row, services: list[str], llm_item: LaneRequirements | None) -> dict:
    keyword_reqs = keyword_extract(row.raw_email, services)
    contact = signature_name(row.raw_email)
    requested, source = keyword_reqs, "Rules"
    if llm_item is not None:
        requested, source = _to_canonical(llm_item.requested_requirements, services), "LLM"
        contact = llm_item.shipper_contact_name or contact

    reasons = []
    if source == "LLM" and set(requested) != set(keyword_reqs):
        reasons.append(f"LLM {requested} ≠ rules {keyword_reqs}")
    if not row.raw_email.strip():
        reasons.append("Empty email")
    return {
        "lane_id": row.lane_id,
        "requested_reqs": requested,
        "rule_reqs": keyword_reqs,
        "shipper_contact": contact,
        "extraction_source": source,
        "needs_review": bool(reasons),
        "extraction_note": "; ".join(reasons),
    }


def _to_canonical(requested: list[str], services: list[str]) -> list[str]:
    """Map the LLM's wording onto official service names; drop invented services."""
    by_lower = {service.lower(): service for service in services}
    matches = {_closest_service(name.strip().lower(), by_lower) for name in requested}
    return [service for service in services if service in matches]


def _closest_service(name: str, by_lower: dict[str, str]) -> str | None:
    if not name:
        return None
    return by_lower.get(name) or next(
        (s for key, s in by_lower.items() if name in key or key in name), None
    )

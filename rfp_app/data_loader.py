"""Data ingestion & standardisation (pipeline step 0)."""

from __future__ import annotations

from pathlib import Path
from typing import IO

import pandas as pd

from . import config

RFP_COLUMNS = {
    "Origin (airport)": "origin",
    "Destination (airport)": "destination",
    "Tons of freight": "tons",
    "Maximum transit time (days)": "max_days",
    "Shipper email / special requirements": "raw_email",
}
TRANSIT_COLUMNS = {
    "Origin (airport)": "origin",
    "Destination (airport)": "destination",
    "Transit time (days)": "transit_days",
    "Available special requirements": "raw_capabilities",
}

Source = str | Path | IO[bytes]


def load_rfp(source: Source = config.DEFAULT_RFP_FILE) -> pd.DataFrame:
    """Shipper RFP sheet: one row per lane (origin-destination pair)."""
    df = _read_sheet(source, config.RFP_SHEET, RFP_COLUMNS)
    df["tons"] = _to_float(df["tons"])
    df["max_days"] = _to_float(df["max_days"])
    df["raw_email"] = df["raw_email"].fillna("").astype(str)
    df.insert(0, "lane_id", range(1, len(df) + 1))
    return df


def load_transit(source: Source = config.DEFAULT_RFP_FILE) -> pd.DataFrame:
    """Transit Table sheet: one row per flight leg the client operates."""
    df = _read_sheet(source, config.TRANSIT_SHEET, TRANSIT_COLUMNS)
    df["transit_days"] = _to_float(df["transit_days"])
    df["capabilities"] = df["raw_capabilities"].apply(parse_capabilities)
    return df


def valid_services(df_transit: pd.DataFrame) -> list[str]:
    """Canonical list of special services offered anywhere in the network."""
    return sorted({cap for caps in df_transit["capabilities"] for cap in caps})


def parse_capabilities(raw: object) -> list[str]:
    """``"Dangerous goods; Fragile handling"`` -> ``["Dangerous goods", "Fragile handling"]``."""
    if pd.isna(raw):
        return []
    items = (item.strip() for item in str(raw).replace(";", ",").split(","))
    return [item for item in items if item and item.lower() != "none"]


def _read_sheet(source: Source, sheet: str, columns: dict[str, str]) -> pd.DataFrame:
    df = pd.read_excel(source, sheet_name=sheet).rename(columns=columns)
    missing = set(columns.values()) - set(df.columns)
    if missing:
        raise ValueError(f"Sheet '{sheet}' is missing columns: {sorted(missing)}")
    for column in ("origin", "destination"):
        df[column] = df[column].astype(str).str.strip().str.upper()
    return df


def _to_float(series: pd.Series) -> pd.Series:
    """Accept decimal commas ("12,5") as well as dots."""
    return series.astype(str).str.replace(",", ".", regex=False).str.strip().astype(float)

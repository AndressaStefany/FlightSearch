"""Central configuration: paths, LLM providers, mailbox identities and pricing constants."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# --------------------------------------------------------------------------- #
# Paths
# --------------------------------------------------------------------------- #
PROJECT_ROOT = Path(__file__).resolve().parents[2]  # rfp_app/core/config.py -> project root
DATA_DIR = PROJECT_ROOT / "data"
MOCK_RFP_FILE = DATA_DIR / "Air_Freight_RFP_Mock_Data.xlsx"  # demo shipper RFP ("Use mock RFP")
# The carrier's own flight network: the same for every RFP, so it is configured, not uploaded.
TRANSIT_FILE = Path(os.getenv("RFP_TRANSIT_FILE", MOCK_RFP_FILE))
DB_PATH = Path(os.getenv("RFP_DB_PATH", DATA_DIR / "rfp_app.db"))

RFP_SHEET = "Shipper RFP"
TRANSIT_SHEET = "Transit Table"

# --------------------------------------------------------------------------- #
# LLM (Google Gemini, cloud)
# --------------------------------------------------------------------------- #
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")

# Tried in order; the next one is used when a model is overloaded/unavailable.
GEMINI_MODELS: list[str] = [
    m.strip()
    for m in os.getenv(
        "GEMINI_MODELS", "gemini-3.8-flash,gemini-3.7-flash,gemini-3.5-flash-lite"
    ).split(",")
    if m.strip()
]

# --------------------------------------------------------------------------- #
# LLM (Ollama, local) - install Ollama, then `ollama pull <OLLAMA_MODEL>`
# --------------------------------------------------------------------------- #
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
# A local model on a CPU can take minutes for a batch of 25 lanes.
OLLAMA_TIMEOUT_SECONDS = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "300"))

# Number of lanes sent to the LLM in a single extraction / parsing call.
LLM_BATCH_SIZE = 25

# --------------------------------------------------------------------------- #
# Company / mailbox identities (mock)
# --------------------------------------------------------------------------- #
COMPANY_NAME = "Air Freight"
RFP_TEAM_EMAIL = "rfp-response@skycargo.example"
PRICING_TEAM_EMAIL = "pricing@skycargo.example"
DEFAULT_SHIPPER_EMAIL = "logistics@shipper.example"

# --------------------------------------------------------------------------- #
# Mock pricing model (used ONLY to generate the simulated pricing-team reply)
# --------------------------------------------------------------------------- #
BASE_RATE_PER_TON = 850.0  # USD per ton, fixed handling component
RATE_PER_TRANSIT_DAY = 45.0  # USD per ton per day in the air network
RATE_PER_EXTRA_LEG = 120.0  # USD per ton per connection (transhipment)
SERVICE_SURCHARGE = {  # USD per ton per special service
    "Dangerous goods": 420.0,
    "Fragile handling": 180.0,
    "High-value security": 350.0,
    "Oversized cargo": 300.0,
    "Temperature controlled (2-8 C)": 390.0,
}
UNKNOWN_SERVICE_SURCHARGE = 250.0
VOLUME_DISCOUNTS = [(60, 0.10), (30, 0.05)]  # (min tons, discount) - first match wins
MOCK_PRICE_NOISE = (0.93, 1.08)  # the simulated team does not quote the formula exactly
MOCK_PRICE_ROUNDING = 5  # USD
MOCK_UNPRICED_SHARE = 0.04  # share of lanes the simulated team "will come back to"

# Kick-off meeting defaults
KICKOFF_DURATION_MIN = 45
KICKOFF_BUSINESS_DAYS_AHEAD = 3
KICKOFF_HOUR = 10

# ✈️ Air Freight RFP Copilot

A Streamlit app that automates proposal development for custom air freight. It reads a shipper's RFP,
extracts each lane's special requirements, routes the lane over the carrier's flight network
(including connections), gets prices from the Pricing team by email, sends the quote, and, once the
shipper accepts, schedules a kick-off and logs the proposal to SQL.

Human checkpoints are marked 🧑‍💼 throughout. An **Agent orchestration** panel shows what each AI
agent is doing.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
echo "GEMINI_API_KEY=your-key" > .env   # optional: without a key the app uses rule-based fallbacks
streamlit run app.py
```

Run the tests with `pytest -q`; they work offline because the LLM is replaced by a fake.
Format and lint with `ruff format . && ruff check .` (rules configured in `pyproject.toml`).

## Workflow

1. **Ingest and analyse.** Load `data/Air_Freight_RFP_Mock_Data.xlsx` (or upload your own). The AI extracts requirements and plans routes.
2. 🧑‍💼 **Review lanes.** Fix requirements, exclude lanes, or choose the fastest route over full compliance.
3. 🧑‍💼 **Pricing request.** Approve the email. A simulated Pricing team replies in free text.
4. 🧑‍💼 **Review prices.** The AI parses the reply. You fill in prices it couldn't find.
5. 🧑‍💼 **Quote.** Approve the quote email to the shipper.
6. 🧑‍💼 **Shipper reply.** The AI classifies the reply. On acceptance, the app schedules a kick-off (.ics) and logs the proposal to SQLite.

Full documentation and pipeline diagrams: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

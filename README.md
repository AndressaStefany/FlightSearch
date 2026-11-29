# Air Freight RFP Copilot

A Streamlit app that automates proposal development for custom air freight. It reads a shipper's RFP,
extracts each lane's special requirements, routes the lane over the carrier's flight network
(including connections), gets prices from the Pricing team by email, sends the quote, and, once the
shipper accepts, schedules a kick-off and logs the proposal to SQL.

Several RFPs can run in parallel: each one is saved as a process at every step and can be
resumed from **Processes** in the sidebar. Human checkpoints are marked 🧑‍💼 throughout. An
**Agent orchestration** panel shows what each AI agent is doing.

## Quick start

Requires Python 3.12 or newer.

**Data file (not in the repository).** The challenge workbook is confidential, so it is not
versioned (`data/*.xlsx` is in `.gitignore`). Copy it to `data/Air_Freight_RFP_Mock_Data.xlsx`
before running the app or the tests: it provides the carrier's Transit Table and the demo
Shipper RFP (**Use mock RFP**). Another Transit Table can be configured with `RFP_TRANSIT_FILE`.

The LLM is optional; choose it under **AI engine** in the
sidebar. Without one, the app uses rule-based fallbacks.

- **Gemini (cloud):** add a key to `.env`:

  ```bash
  echo "GEMINI_API_KEY=your-key" > .env
  ```

- **Ollama (local):** install [Ollama](https://ollama.com/download), then pull the default model
  (about 4.7 GB). Use another model with `OLLAMA_MODEL=<name>` in `.env`.

  ```bash
  ollama pull qwen2.5:7b
  ```

### Option 1: uv (recommended)

[uv](https://docs.astral.sh/uv/) installs the exact versions pinned in `uv.lock`.

```bash
uv sync                        # create .venv and install app + dev dependencies
uv run streamlit run app.py    # start the app
uv run pytest -q               # tests (offline: the LLM is replaced by a fake)
uv run ruff format . && uv run ruff check .   # formatter + linter (rules in pyproject.toml)
```

Add a dependency with `uv add <package>` (or `uv add --dev <package>` for tooling), then refresh the
pip file below with:

```bash
uv export --format requirements-txt --no-hashes --all-groups --no-emit-project -o requirements.txt
```

### Option 2: pip (without uv)

`requirements.txt` is generated from `uv.lock`, so it pins the same versions (app and dev tools).

```bash
python3 -m venv .venv && source .venv/bin/activate   # on Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
pytest -q
ruff format . && ruff check .
```

## Workflow

1. **Ingest and analyse.** A new process starts empty: upload the shipper's RFP (a workbook with a `Shipper RFP` sheet) or switch on **Use mock RFP**. The carrier's Transit Table is configured once (`RFP_TRANSIT_FILE`, default: the mock workbook). The AI extracts requirements; a graph search (Dijkstra) plans routes.
2. 🧑‍💼 **Review lanes.** Flagged lanes show the reason next to the 🚩. Fix requirements, exclude lanes, or choose the fastest route over full compliance (the table shows what the faster route gives up).
3. 🧑‍💼 **Pricing request.** Approve the email. A simulated Pricing team replies in free text.
4. 🧑‍💼 **Review prices.** The AI parses the reply. You fill in prices it couldn't find.
5. 🧑‍💼 **Quote.** Approve the quote email to the shipper.
6. 🧑‍💼 **Shipper reply.** The AI classifies the reply. On acceptance, the app schedules a kick-off (.ics) and logs the proposal to SQLite.

Everything is stored in SQLite (`data/rfp_app.db`): processes, e-mails, agent events and the final
proposals. Browse it in the app's **Database** tab or with any SQLite viewer.

## Project layout

```
app.py          Streamlit entry point
rfp_app/
  core/         settings, domain models, AgentContext, agent log
  agents/       the four AI agents: extraction, routing, pricing, customer e-mails
  adapters/     LLM providers (Gemini / Ollama), SQLite, Excel loader, calendar invite
  pipeline/     pipeline logic the screens trigger, process snapshots
  ui/           Streamlit screens
tests/          offline test suite
```

Full documentation and pipeline diagrams: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

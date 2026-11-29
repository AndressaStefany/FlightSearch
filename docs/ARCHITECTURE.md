# Air Freight RFP Copilot — Technical Documentation

An AI-assisted Streamlit app that helps an air-freight carrier's **RFP Response Team** turn a shipper's
Request for Proposal into a priced, routed proposal. It also coordinates the Pricing team, sends the
quote, and handles the hand-off once the shipper accepts.

---

## 1. Problem summary

| Input | Content |
|---|---|
| **Shipper RFP** (sheet `Shipper RFP`, uploaded per process) | One row per lane: origin, destination, tons, max transit days, free-text email with special requirements |
| **Transit Table** (sheet `Transit Table`, configured once) | One row per flight the carrier operates: origin, destination, transit days, special services available on that flight |

| Output (per lane) | How it is produced |
|---|---|
| Route (sequence of airports) | Shortest path on the flight network (NetworkX / Dijkstra) |
| Fulfilled vs. **not** fulfilled requirements | A service counts only if it is available on **every leg** |
| Recommended price per ton | Requested from the Pricing team by email, then parsed from their unstructured reply |

Then: email the quote → if the shipper accepts → **schedule a kick-off meeting** and **log the
proposal in SQL**.

---

## 2. Solution pipeline

```mermaid
flowchart TD
    classDef ai fill:#DCEBFF,stroke:#3B6FD8,color:#0B1F44
    classDef human fill:#FFE3B8,stroke:#D98A00,color:#3D2600
    classDef ext fill:#F3E8FF,stroke:#8B5CF6,color:#2E1065
    classDef sys fill:#E5E7EB,stroke:#6B7280,color:#111827

    A[(Shipper RFP upload<br/>+ configured Transit Table)]:::sys --> B[0 · Data Loader<br/>standardise columns, parse capabilities]:::sys
    B --> C[1 · Extraction Agent<br/>email → requirements<br/>LLM + rule-based cross-check]:::ai
    C --> D[2 · Routing Agent<br/>constrained Dijkstra on flight graph<br/>fulfilled / unfulfilled / deadline]:::ai
    D --> H1{{🧑‍💼 Checkpoint 1<br/>review requirements & routes<br/>edit · exclude · choose fastest}}:::human
    H1 -- edits --> D
    H1 --> E[3 · Pricing Agent<br/>draft pricing-request email]:::ai
    E --> H2{{🧑‍💼 Checkpoint 2<br/>approve & send to Pricing}}:::human
    H2 --> P[/Pricing team — simulated<br/>unstructured reply/]:::ext
    P --> F[4 · Pricing Agent<br/>parse reply → USD/ton<br/>LLM + regex fallback]:::ai
    F --> H3{{🧑‍💼 Checkpoint 3<br/>review prices, fill missing}}:::human
    H3 --> G[5 · Comms Agent<br/>compose quote email]:::ai
    G --> H4{{🧑‍💼 Checkpoint 4<br/>approve & send quote}}:::human
    H4 --> S[/Shipper reply<br/>simulated or pasted/]:::ext
    S --> K[6 · Comms Agent<br/>classify intent]:::ai
    K --> H5{{🧑‍💼 Checkpoint 5<br/>confirm outcome}}:::human
    H5 -- accepted --> M[📅 Schedule kick-off<br/>.ics invite]:::sys
    H5 -- accepted --> DB[(🗄️ SQLite<br/>proposal + lanes)]:::sys
    H5 -- changes requested --> H3
    H5 -- declined --> DB
```

Legend: **blue** = AI agent, **orange hexagon** = human checkpoint (the app stops and waits),
**purple** = external party, **grey** = system action.

The same diagram renders live in the app's **🗺️ Pipeline** tab. Completed steps turn green and the
current step turns amber. A Graphviz version is in [`pipeline.dot`](pipeline.dot).

### Interaction sequence

```mermaid
sequenceDiagram
    actor U as RFP Team (human)
    participant App as Orchestrator (Streamlit)
    participant AI as AI Agents
    participant PT as Pricing team (mock)
    participant SH as Shipper
    participant DB as SQLite

    Note over App,DB: Every stage change saves the process (processes table: stage + state JSON),<br/>so it can be resumed later. Agent events and e-mails are logged as they happen.
    U->>App: Upload RFP / start analysis
    App->>AI: Extract requirements (LLM), plan routes (Dijkstra)
    AI-->>App: Lanes + flags
    App-)DB: Save process (Review lanes)
    App-->>U: 🧑‍💼 Review lanes
    U->>App: Approve
    App->>AI: Draft pricing request
    App-)DB: Save process (Pricing request)
    App-->>U: 🧑‍💼 Approve email
    App->>PT: Pricing request email
    PT-->>App: Unstructured reply
    App-)DB: Log both e-mails, save process (Review prices)
    App->>AI: Parse prices
    App-->>U: 🧑‍💼 Review prices
    App->>AI: Compose quote
    App-)DB: Save process (Quote)
    App-->>U: 🧑‍💼 Approve quote
    App->>SH: Quote email
    App-)DB: Log e-mail, save process (Customer reply)
    SH-->>App: Reply
    App->>AI: Classify intent
    App-->>U: 🧑‍💼 Confirm outcome
    App->>DB: Log proposal + lanes + meeting, save process (Done)
    App->>SH: Kick-off invitation (.ics)
```

---

## 3. Where a human is required

| # | Checkpoint | Why a human is needed | What the user can do |
|---|---|---|---|
| 1 | Review requirements & routes | The LLM may misread an email. Some lanes have no compliant route, or the compliant route is too slow — a commercial trade-off. | Edit requirements (multiselect) and re-plan, exclude lanes, swap to the *fastest* route |
| 2 | Send to Pricing | Emails leave the team | Edit the email body |
| 3 | Review prices | The Pricing team may leave lanes unpriced ("will come back to you"), and parsing can be wrong | Edit or fill prices, exclude lanes. **Approval is blocked until every included lane has a price** |
| 4 | Send quote | It is a commercial commitment | Edit the quote freely |
| 5 | Confirm outcome | The intent classification must be confirmed before DB writes and invites | Override the intent; choose the kick-off date and time |

Flags the AI raises (shown in the review table's 🚩 column, together with the reason):

* **Extraction disagreement:** the LLM and the keyword extractor returned different requirements.
* **Requirement not available on every leg** of the best route.
* **Transit time exceeds the shipper's maximum**, with the faster alternative shown.
* **No route** between the airports in the network.
* **Missing price** in the Pricing team's reply.

---

## 4. Agent orchestration panel

Every agent receives an `AgentContext` (LLM client + `AgentLog`) and writes events (`start`, `tool`, `llm`, `warning`, `success`,
`human`…). The right-hand panel streams them newest-first and shows what the pipeline is
**waiting for**. Events are also saved to the `agent_events` table as an audit trail (no `.log`
file): browse it in the app's **🗄️ Database** tab, or open `data/rfp_app.db` with any SQLite viewer.
Example:

```
14:59:56 🛠️ Routing Agent — Built flight network graph (20 airports, 100 flight legs)
14:59:56 ⚠️ Routing Agent — Routing done: 45 lanes fully compliant, 55 need human review
14:59:56 🧑‍💼 Orchestrator — Waiting for human review of requirements & routes
```

---

## 5. Code structure

```
FlightSearch/
├── app.py                  # entry point: wires sidebar, panel, tabs and workflow steps
├── rfp_app/
│   ├── core/                  # shared building blocks, no I/O
│   │   ├── config.py          # paths, LLM providers (Gemini, Ollama), mock pricing constants, mailbox identities
│   │   ├── models.py          # value objects: RfpInfo, Email, Proposal, Meeting, ProcessRecord
│   │   ├── context.py         # AgentContext = LLM client + log, injected into every agent
│   │   └── agent_log.py       # AgentEvent / AgentLog / AgentLogger → orchestration panel + DB audit
│   ├── agents/                # the four AI agents
│   │   ├── extraction.py      # Agent 1: extract_requirements(), keyword_extract()
│   │   ├── routing.py         # Agent 2: RouteNetwork, LaneRequest, plan_route(), plan_all_routes()
│   │   ├── pricing.py         # Agent 3: compose_pricing_request(), mock_pricing_reply(), parse_pricing_reply()
│   │   └── emails.py          # Agent 4: compose_quote_email(), classify_customer_reply()
│   ├── adapters/              # boundaries with the outside world
│   │   ├── llm.py             # LLMClient protocol, GeminiClient (retry + fallback + cooldown), OllamaClient, OfflineClient
│   │   ├── database.py        # Database: SQLite schema + read/write helpers
│   │   ├── data_loader.py     # load_rfp(), load_transit(), valid_services()
│   │   └── scheduling.py      # next_business_slot(), build_kickoff_meeting(), to_ics()
│   ├── pipeline/              # logic the screens trigger
│   │   ├── workflow.py        # pure pipeline logic: analyse_rfp(), human edits and overrides
│   │   └── snapshot.py        # encode()/decode(): one RFP process's session state ↔ JSON
│   └── ui/                    # Streamlit screens
│       ├── state.py           # Stage enum, session state, process save/switch, cached DB / Gemini / Ollama clients, mock mailbox
│       ├── widgets.py         # human checkpoint banner, step expander, e-mail editor, one-click action button
│       ├── sidebar.py         # process switcher, RFP settings, AI engine choice (Gemini / Ollama / rules)
│       ├── panel.py           # agent orchestration panel + stepper
│       ├── analysis_steps.py  # steps 1-2 (ingest, lane review)
│       ├── pricing_steps.py   # steps 3-4 (pricing request, price review)
│       ├── closing_steps.py   # steps 5-6 (quote, shipper reply, kick-off)
│       ├── tabs.py            # mailbox, database and pipeline tabs
│       └── diagram.py         # Graphviz DOT for pipeline + per-lane route (pure, no Streamlit)
├── tests/                  # offline pytest suite (fake LLM): agents, workflow, LLM, processes, diagram
├── .streamlit/config.toml  # Streamlit settings (hides the Deploy button and developer menu)
├── pyproject.toml          # dependencies + Ruff + pytest configuration (versions locked in uv.lock)
├── requirements.txt        # exported from uv.lock for pip users
├── docs/                   # this file + pipeline.dot (Graphviz version of the pipeline)
└── data/                   # challenge workbook (not versioned, copy it here) + rfp_app.db (created at runtime)
```

The rules that matter: nothing outside `app.py` and `rfp_app/ui/` imports Streamlit, only
`adapters/llm.py` talks to an LLM provider, and agents depend on the `LLMClient` protocol, never on a
provider. So agents and pipeline run (and are tested) without a browser or network.

### 5.1 `data_loader`
* The two inputs come from different places. The **Transit Table** is the carrier's own network,
  the same for every RFP, so it is read from the file in `RFP_TRANSIT_FILE` (default: the
  `Transit Table` sheet of the mock workbook) and never uploaded. The **Shipper RFP** is the input
  of each process: a new process starts empty, and step 1 takes an uploaded workbook with a
  `Shipper RFP` sheet or, for demos, the mock RFP (**Use mock RFP** toggle, off by default).
* Renames columns to `origin, destination, tons, max_days, raw_email` and
  `origin, destination, transit_days, raw_capabilities`.
* Accepts decimal commas, upper-cases airport codes, and splits capabilities on `;`/`,` into a list.
* Adds `lane_id` (1-based row number). Every other step joins on it.

### 5.2 `extraction` — Agent 1
* Sends **batches of 25 emails** per LLM call (100 lanes → 4 calls) with a Pydantic response
  schema (`ExtractionBatch`).
* `_to_canonical()` maps the LLM's wording onto the canonical service names and drops any invented
  service.
* `keyword_extract()` (regex keywords) **always runs**. It is the fallback when the LLM is
  unavailable and a cross-check when it is not: a disagreement sets `needs_review=True`.
* Output columns: `requested_reqs, rule_reqs, shipper_contact, extraction_source, needs_review, extraction_note`.

### 5.3 `routing` — Agent 2
* Builds a directed graph: airports are nodes, flights are edges weighted by `transit_days`, and each
  edge carries its `services`.
* For the requested set *R*, it tries subsets from largest to smallest. For each subset it runs
  Dijkstra on the sub-graph of legs offering that subset, and stops at the first size that yields any
  path. Candidates are ranked by **(#requirements fulfilled, on time, fewer days)**. Sub-graphs are
  cached (`lru_cache`), and with at most 5 services this is at most 32 searches per lane.
* **Why Dijkstra and not A\*:** A\* only beats Dijkstra with a good heuristic (a lower bound on the
  days left). The Transit Table has no airport coordinates, so there is no natural one, and with a
  zero heuristic A\* is Dijkstra. The network is also small (20 airports, 100 legs), so each search
  takes microseconds. On a much larger network, the unconstrained shortest distance would be an
  admissible A\* heuristic for the constrained sub-graphs.
* Always computes the **fastest unconstrained route** (`alt_route`) so a human can trade compliance
  for speed. The review table shows what that route gives up (`alt_unfulfilled`, "Alt NOT
  fulfilled"), so the trade-off is visible before ticking *Use fastest*.
* Output columns: `route, path, legs, num_legs, total_days, within_deadline, fulfilled_requirements,
  unfulfilled_requirements, requires_human_review, routing_note, alt_*`.

### 5.4 `pricing` — Agent 3
* `compose_pricing_request()` writes one line per lane: route, days, legs, services we *can*
  provide, and services we can't.
* `mock_pricing_reply()` **simulates the Pricing team**. It uses a cost-plus `reference_price()`
  (base + per-day + per-connection + service surcharges − volume discount) with ±8% noise. The
  reply mixes formats (`$1,950 per ton`, `USD 1950/t`, `1.95k/ton`, `$1.95/kg`,
  `1,950 dollars a tonne`) and randomly leaves ~4% of lanes unpriced, so the parser and the human
  checkpoint are exercised.
* `parse_pricing_reply()` asks the LLM to return USD per **ton**, converting $/kg and "k". A regex
  parser runs alongside as a fallback and cross-check (a mismatch is written to `pricing_note`).

### 5.5 `emails` — Agent 4
* `compose_quote_email()` writes, per lane: route, transit time compared with the maximum, fulfilled
  and **not** fulfilled services, price per ton, and lane total. It adds a grand total and explicit
  wording for lanes that can't be served.
* `classify_customer_reply()` sorts a reply into `accepted | changes_requested | declined | unclear`,
  using the LLM with a keyword fallback.

### 5.6 `scheduling` and `database`
* The kick-off defaults to **3 business days ahead at 10:00** for 45 minutes, and the user can change
  it. `to_ics()` produces a standard iCalendar invite to download.
* SQLite tables:

| Table | Key columns |
|---|---|
| `proposals` | id, rfp_name, shipper, status (`ACCEPTED`/`DECLINED`), num_lanes, total_tons, total_value_usd, quote_body |
| `proposal_lanes` | proposal_id → lane_id, origin, destination, tons, route, total_days, within_deadline, requested/fulfilled/unfulfilled (JSON), price_per_ton_usd, lane_value_usd |
| `meetings` | proposal_id, title, start, end, attendees, agenda |
| `emails` | direction (OUTBOUND/INBOUND), sender, recipient, subject, body |
| `agent_events` | agent, kind, message, detail, created_at |
| `processes` | rfp_name, stage, state (JSON snapshot), source_file (shipper RFP workbook, uploaded or mock), created_at, updated_at |

* **Parallel processes.** Each RFP is a *process*. It is saved to `processes` when the analysis
  starts and again at every stage change: `goto()` in `ui/state.py` is the only place the stage
  changes, so it is also the only place that saves. `snapshot.py` turns the session values (lanes
  DataFrame, e-mails, classification, meeting, agent events, RFP settings) into JSON and back, with
  one codec per key, and never uses pickle. The sidebar lists the processes that are not done yet
  (**Processes**). Picking one saves the current process and restores the chosen one, including
  its orchestration log and shipper RFP workbook; **➕ New RFP** starts an empty one. The
  `processes` table is also browsable in the Database tab (id, RFP name, stage, dates), without the
  JSON snapshot and the workbook.

### 5.7 `llm`, `context` and `workflow`
* Agents depend on the `LLMClient` protocol (`generate(request, log) -> parsed | None`), never on
  a vendor SDK. `GeminiClient` calls Gemini with a Pydantic `response_schema` and `temperature=0`,
  tries each model in `GEMINI_MODELS` with a 30 s timeout, and after a total failure pauses LLM calls
  for 120 s (a circuit breaker). When a model reports it is busy (HTTP 429/500/503/504) the same
  model is retried up to 3 times with exponential backoff (2 s, 4 s); other errors (e.g. 404,
  invalid JSON) skip straight to the next model. `OllamaClient` calls a local Ollama server over its
  REST API (`/api/chat`, stdlib HTTP, no extra dependency) with the Pydantic JSON schema as `format`
  and `temperature=0`; a failure (server down, timeout, invalid JSON) falls back to the rules.
  `OfflineClient` always returns `None`. Adding another provider means writing one more class with
  the same `generate` method.
* The sidebar's **AI engine** radio picks the client from an `ENGINES` table (`ui/sidebar.py`):
  Gemini (needs `GEMINI_API_KEY`), Ollama (needs the server running with `OLLAMA_MODEL` pulled,
  probed via `/api/tags`) or rules only. The first ready engine is the default; choosing one that
  is not ready shows a warning and runs on the deterministic fallbacks.
* `AgentContext(llm, log)` is built once in `app.py` and passed to every agent; tests pass a fake
  LLM instead of patching modules.
* `workflow.py` holds the pipeline logic the UI triggers (analysis, re-planning, fastest-route
  overrides, applying edited requirements and prices) as pure DataFrame-in/DataFrame-out functions.

### 5.8 Clean-code principles in the code
The rules of the `clean-code` skill (`.claude/skills/clean-code/`) and where each one shows up:

| Principle | Where it is applied |
|---|---|
| Dispatch table (polymorphism over switch) | `_confirm_outcome()` in `ui/closing_steps.py` maps each outcome to its controls, and `ENGINES` in `ui/sidebar.py` maps each AI engine to its readiness check and client, instead of `if`/`elif` chains |
| Dependency inversion / separate construction from use | Agents depend on the `LLMClient` protocol; `AgentContext` is built once in `app.py` (`main()`) and injected, so tests pass a `FakeLLM` |
| Wrap third-party code behind thin adapters | `GeminiClient` and `OllamaClient` in `adapters/llm.py` are the only code that talks to an LLM provider; Streamlit is confined to `app.py` and `rfp_app/ui/` |
| Expected failures as values / never swallow errors | `GeminiClient._attempt()` returns the exception so `_try_model()` decides between retrying and moving on; every failure is logged to the orchestration panel |
| Pure core, I/O at the edges | `workflow.py` and the agents are DataFrame-in/DataFrame-out; session state, widgets and the database live at the edges (`ui/`, `database.py`) |
| No boolean flag arguments | The LLM on/off switch is a choice of `LLMClient` (`GeminiClient`, `OllamaClient` or `OfflineClient`), not a `use_llm=True` argument |
| DRY | Every table insert goes through one `_insert()` helper in `database.py`; the quote total comes from `pricing.total_value()` for the UI, the e-mail and the database; every action button uses `action_button()` (`ui/widgets.py`), which greys the button out while its action runs so a double click cannot send an e-mail or save a proposal twice |
| YAGNI | Unused code such as a proposal status updater was removed rather than kept "just in case" |
| No magic numbers | Named constants (`ATTEMPTS_PER_MODEL`, `COOLDOWN_SECONDS`, `MOCK_PRICE_NOISE`, the `Stage` enum) |
| Formatter and linter | Ruff, configured in `pyproject.toml` with the skill's rule set and limits (max 3 arguments, 20 statements, complexity 10) |

---

## 6. Running

```bash
uv sync                                       # install the versions pinned in uv.lock
echo "GEMINI_API_KEY=..." > .env              # optional – Gemini in the cloud
ollama pull qwen2.5:7b                        # optional – local LLM (Ollama installed and running)
uv run streamlit run app.py
uv run pytest -q                              # offline tests
uv run ruff format . && uv run ruff check .   # formatter + linter (clean-code rules, see pyproject.toml)
```

Dependencies are declared once in `pyproject.toml` and locked in `uv.lock`. Without uv, use
`pip install -r requirements.txt` in a virtual environment: that file is exported from `uv.lock`
(see the README) and is never edited by hand.

Environment variables: `GEMINI_API_KEY`, `GEMINI_MODELS` (comma-separated fallback list),
`OLLAMA_HOST` (default `http://localhost:11434`), `OLLAMA_MODEL` (default `qwen2.5:7b`),
`OLLAMA_TIMEOUT_SECONDS` (default 300),
`RFP_DB_PATH` (default `data/rfp_app.db`), `RFP_TRANSIT_FILE` (the carrier's Transit Table workbook,
default `data/Air_Freight_RFP_Mock_Data.xlsx`).

---

## 7. Assumptions & limitations

* **The challenge workbook is not in the repository.** It is confidential, so `data/*.xlsx` is
  git-ignored and the file must be copied to `data/Air_Freight_RFP_Mock_Data.xlsx` by hand. It
  holds both the Transit Table (default `RFP_TRANSIT_FILE`) and the demo Shipper RFP.
* **Emails are mocked.** Nothing is sent; every message is stored in the `emails` table and shown in
  the Mailbox tab. Real delivery would replace `send_email()` in `rfp_app/ui/state.py` with SMTP, Gmail or Graph.
* **The Pricing team is simulated** by `mock_pricing_reply()`. A real reply can be pasted into the
  Step 4 text area and re-parsed.
* The whole sheet is treated as **one RFP from one shipper** (the emails are signed "Maya").
* Routing minimises **transit days**, not cost, and ignores connection or dwell times and capacity.
* **Ollama runs on this machine.** On a CPU a 7B model can take minutes per batch of 25 lanes, and
  a small model misreads more emails than Gemini; the rule-based cross-check flags disagreements.
  `OllamaClient` has no retry or cooldown: each failed call falls back to the rules at once.
* Only accepted and declined proposals are saved to `proposals`. "Changes requested" loops back to
  price review.
* **Processes are saved per stage.** Edits made inside a step and not yet confirmed (for example a
  price typed but not approved) are lost if the browser tab is closed, but they are kept when you
  switch processes. If the same process is open in two tabs, the last save wins. Finished processes
  leave the sidebar list; their proposal stays in `proposals`.

---

## 8. Next steps

* **Login (SSO).** Every process is visible to everyone who opens the app, which suits a single
  RFP team. To link processes to users, add the company's single sign-on with Streamlit's built-in
  OIDC support (`st.login` / `st.user`), not a homemade login, plus a `user` column on `processes`
  to filter "my processes".
* **Real inbox.** The Pricing reply is simulated and arrives at once. With real e-mail, a small job
  polling the inbox (or a mail-server webhook) would match each reply to its process and move it
  from *Pricing request* to *Review prices*. The sidebar already shows the stage each process is waiting at.
* **Agent events per process.** `agent_events` has no `process_id`, so with several RFPs in
  parallel their events are mixed and can only be told apart by time. Adding a `process_id` column
  (written by the `AgentLog` sink in `ui/state.py`) would give each process its own audit trail.
* **Transit Table from the operations system.** The flight network is a configured file today
  (`RFP_TRANSIT_FILE`). In production it would be read from the carrier's network/schedule system,
  so every RFP is routed on the current flights without anyone maintaining a spreadsheet.

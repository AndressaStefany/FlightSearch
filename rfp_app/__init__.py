"""AI-powered Air Freight RFP automation package.

Sub-packages (Streamlit only in ui; LLM providers only in adapters.llm)
-----------------------------------------------------------------------
core      config (settings), models (domain dataclasses), context (AgentContext),
          agent_log (events behind the "Agent orchestration" panel).
agents    extraction (Agent 1, emails -> requirements), routing (Agent 2, Dijkstra on the
          flight network), pricing (Agent 3, Pricing-team round trip), emails (Agent 4,
          quote + customer reply classification).
adapters  llm (Gemini / Ollama / offline), database (SQLite), data_loader (Excel workbooks),
          scheduling (kick-off meeting + .ics invite).
pipeline  workflow (pipeline logic the UI triggers), snapshot (save / resume processes).
ui        Streamlit screens, session state and diagrams.
"""

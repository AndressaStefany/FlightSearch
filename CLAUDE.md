# FlightSearch – Air Freight RFP Copilot

## Code standards
- Follow the `clean-code` skill (`.claude/skills/clean-code/SKILL.md`) for every code change, refactor or review in this repo.
- After code changes run `.venv/bin/ruff format . && .venv/bin/ruff check .` and `.venv/bin/python -m pytest -q`; both must pass.
- Agents get dependencies through `AgentContext` (LLM client + log); never import Streamlit outside `rfp_app/ui/` or a vendor SDK outside `rfp_app/llm.py`.

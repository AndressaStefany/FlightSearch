# FlightSearch – Air Freight RFP Copilot

## Code standards
- Follow the `clean-code` skill (`.claude/skills/clean-code/SKILL.md`) for every code change, refactor or review in this repo.
- After code changes run `uv run ruff format . && uv run ruff check .` and `uv run pytest -q`; both must pass.
- Dependencies are managed with uv: change them with `uv add` / `uv remove` (never by editing `requirements.txt`), then regenerate `requirements.txt` with the `uv export` command in the README.
- Agents get dependencies through `AgentContext` (LLM client + log); never import Streamlit outside `app.py` and `rfp_app/ui/`, or a vendor SDK outside `rfp_app/adapters/llm.py` (and its tests).

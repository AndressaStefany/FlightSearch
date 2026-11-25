"""AI-powered Air Freight RFP automation package.

Modules
-------
config       Central settings (paths, model names, business constants).
agent_log    Event log that feeds the "Agent orchestration" panel.
data_loader  Reads and standardises the Shipper RFP and Transit Table.
llm          Thin Gemini wrapper with model fallback + offline detection.
extraction   Agent 1 - turns raw shipper emails into structured requirements.
routing      Agent 2 - finds multi-leg routes on the flight network (NetworkX).
pricing      Agent 3 - pricing-team e-mail round trip (request, mock reply, parse).
emails       Agent 4 - quote e-mail composition + customer reply classification.
scheduling   Kick-off meeting creation (.ics invite).
database     SQLite persistence (proposals, lanes, meetings, e-mails, agent log).
"""

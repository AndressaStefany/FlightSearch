from types import SimpleNamespace

import pytest
from google.genai import errors
from pydantic import BaseModel

from rfp_app.adapters import llm
from rfp_app.adapters.llm import GeminiClient, OllamaClient, StructuredRequest, ollama_ready
from rfp_app.core.agent_log import AgentLog


class Answer(BaseModel):
    text: str


REQUEST = StructuredRequest(agent="Test", system="", prompt="hi", schema=Answer)
OVERLOADED = errors.ServerError(503, {"error": {"code": 503, "message": "overloaded"}})
NOT_FOUND = errors.ClientError(404, {"error": {"code": 404, "message": "no such model"}})


class FakeModels:
    """Plays back one scripted outcome per call: an exception to raise or a parsed answer."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def generate_content(self, model, **_request):
        self.calls.append(model)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(parsed=outcome, text="")


@pytest.fixture
def waits(monkeypatch):
    slept = []
    monkeypatch.setattr(llm.time, "sleep", slept.append)
    return slept


def client_with(outcomes, models=("model-a", "model-b")):
    client = GeminiClient(api_key="test-key", models=list(models))
    client._sdk = SimpleNamespace(models=FakeModels(outcomes))
    return client


def test_busy_model_is_retried_with_backoff_before_switching(waits):
    client = client_with([OVERLOADED, OVERLOADED, Answer(text="ok")])

    assert client.generate(REQUEST, AgentLog()) == Answer(text="ok")
    assert client._sdk.models.calls == ["model-a"] * 3
    assert waits == [2.0, 4.0]


def test_permanent_error_moves_straight_to_the_next_model(waits):
    client = client_with([NOT_FOUND, Answer(text="ok")])

    assert client.generate(REQUEST, AgentLog()) == Answer(text="ok")
    assert client._sdk.models.calls == ["model-a", "model-b"]
    assert waits == [llm.RETRY_PAUSE_SECONDS]  # only the pause between models, no backoff


def test_model_still_busy_after_all_attempts_falls_back_to_next_model(waits):
    client = client_with([OVERLOADED] * llm.ATTEMPTS_PER_MODEL + [Answer(text="ok")])

    assert client.generate(REQUEST, AgentLog()) == Answer(text="ok")
    assert client._sdk.models.calls == ["model-a"] * llm.ATTEMPTS_PER_MODEL + ["model-b"]
    assert waits == [2.0, 4.0, llm.RETRY_PAUSE_SECONDS]


def fake_ollama_server(monkeypatch, reply):
    """Replaces the HTTP call; ``reply`` is the decoded JSON body or an exception to raise."""
    sent = []

    def http_json(url, _timeout, payload=None):
        sent.append((url, payload))
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(llm, "_http_json", http_json)
    return sent


def test_ollama_answer_is_parsed_with_the_request_schema(monkeypatch):
    sent = fake_ollama_server(monkeypatch, {"message": {"content": '{"text": "ok"}'}})

    answer = OllamaClient("http://ollama:11434/", "qwen", 60).generate(REQUEST, AgentLog())

    assert answer == Answer(text="ok")
    url, payload = sent[0]
    assert url == "http://ollama:11434/api/chat"
    assert payload["format"] == Answer.model_json_schema()


def test_ollama_failure_defers_to_the_deterministic_fallback(monkeypatch):
    fake_ollama_server(monkeypatch, ConnectionRefusedError("server down"))
    log = AgentLog()

    assert OllamaClient("http://ollama:11434", "qwen", 60).generate(REQUEST, log) is None
    assert log.events[-1].kind == "warning"


@pytest.mark.parametrize(
    ("reply", "ready"),
    [
        ({"models": [{"name": "qwen:latest"}]}, True),
        ({"models": [{"name": "llama3.2:3b"}]}, False),
        (ConnectionRefusedError("server down"), False),
    ],
)
def test_ollama_is_ready_only_when_running_with_the_model_pulled(monkeypatch, reply, ready):
    fake_ollama_server(monkeypatch, reply)

    assert ollama_ready("http://ollama:11434", "qwen") is ready

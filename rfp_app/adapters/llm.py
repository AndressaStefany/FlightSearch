"""LLM adapter.

Agents depend only on the ``LLMClient`` protocol, never on a vendor SDK, so the
provider can be swapped (Gemini in the cloud or Ollama on this machine) and tests can inject a
fake.
A client returns ``None`` when it cannot answer; every agent then falls back to
its deterministic implementation.
"""

from __future__ import annotations

import json
import time
import urllib.request
from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel

from ..core.agent_log import AgentLog, AgentLogger

REQUEST_TIMEOUT_MS = 30_000
RETRY_PAUSE_SECONDS = 1.5
ATTEMPTS_PER_MODEL = 3
BACKOFF_BASE_SECONDS = 2.0  # waits 2 s, then 4 s, before re-calling a busy model
TRANSIENT_STATUS_CODES = frozenset({429, 500, 503, 504})  # busy / rate-limited, worth retrying
COOLDOWN_SECONDS = 120  # after every model failed, skip the LLM instead of hanging the UI
ERROR_PREVIEW_CHARS = 300
OLLAMA_PROBE_TIMEOUT_SECONDS = 2  # the sidebar asks on every rerun, so it must answer fast


@dataclass(frozen=True)
class StructuredRequest[T: BaseModel]:
    agent: str
    system: str
    prompt: str
    schema: type[T]


class LLMClient(Protocol):
    def generate[T: BaseModel](self, request: StructuredRequest[T], log: AgentLog) -> T | None: ...


class OfflineClient:
    """Used when the LLM is disabled: always defers to the deterministic fallback."""

    def generate[T: BaseModel](self, request: StructuredRequest[T], log: AgentLog) -> T | None:
        log.agent(request.agent).info("LLM disabled - using deterministic fallback")
        return None


class GeminiClient:
    """Google Gemini with JSON-schema output, same-model retry, model fallback and a cooldown."""

    def __init__(self, api_key: str, models: list[str]):
        from google import genai
        from google.genai import errors, types

        self._types = types
        self._api_error = errors.APIError
        self._sdk = genai.Client(
            api_key=api_key, http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_MS)
        )
        self._models = models
        self._cooldown_until = 0.0

    def generate[T: BaseModel](self, request: StructuredRequest[T], log: AgentLog) -> T | None:
        logger = log.agent(request.agent)
        if time.time() < self._cooldown_until:
            logger.info("LLM in cooldown after a recent outage - using deterministic fallback")
            return None
        for model in self._models:
            result = self._try_model(model, request, logger)
            if result is not None:
                return result
            time.sleep(RETRY_PAUSE_SECONDS)
        self._cooldown_until = time.time() + COOLDOWN_SECONDS
        logger.warning(
            "All Gemini models failed - using deterministic fallback",
            f"LLM paused for {COOLDOWN_SECONDS}s",
        )
        return None

    def _try_model[T: BaseModel](
        self, model: str, request: StructuredRequest[T], logger: AgentLogger
    ) -> T | None:
        """Re-call the same model with exponential backoff while it reports being busy."""
        for attempt in range(1, ATTEMPTS_PER_MODEL + 1):
            outcome = self._attempt(model, request, logger)
            if not isinstance(outcome, Exception):
                return outcome
            if not self._is_transient(outcome) or attempt == ATTEMPTS_PER_MODEL:
                return None
            delay = BACKOFF_BASE_SECONDS * 2 ** (attempt - 1)
            logger.info(
                f"{model} is busy - retrying in {delay:g}s",
                f"attempt {attempt + 1} of {ATTEMPTS_PER_MODEL}",
            )
            time.sleep(delay)
        return None

    def _attempt[T: BaseModel](
        self, model: str, request: StructuredRequest[T], logger: AgentLogger
    ) -> T | Exception:
        logger.emit("llm", f"Calling {model}", f"{len(request.prompt):,} chars of input")
        try:
            response = self._sdk.models.generate_content(
                model=model, contents=request.prompt, config=self._config(request)
            )
            return response.parsed or request.schema.model_validate_json(response.text)
        # Boundary with a remote service: HTTP errors, timeouts and invalid JSON come back as a
        # value so the caller decides between retrying and moving on. Recorded, not swallowed.
        except Exception as exc:
            logger.warning(f"{model} failed: {type(exc).__name__}", str(exc)[:ERROR_PREVIEW_CHARS])
            return exc

    def _is_transient(self, error: Exception) -> bool:
        return isinstance(error, self._api_error) and error.code in TRANSIENT_STATUS_CODES

    def _config(self, request: StructuredRequest):
        return self._types.GenerateContentConfig(
            system_instruction=request.system,
            response_mime_type="application/json",
            response_schema=request.schema,
            temperature=0.0,
        )


def gemini_configured(api_key: str | None) -> bool:
    if not api_key:
        return False
    try:
        from google import genai  # noqa: F401
    except ImportError:
        return False
    return True


class OllamaClient:
    """A local Ollama server via its REST API (stdlib HTTP, no SDK); JSON constrained by schema."""

    def __init__(self, host: str, model: str, timeout_seconds: float):
        self._host = host.rstrip("/")
        self._model = model
        self._timeout = timeout_seconds

    def generate[T: BaseModel](self, request: StructuredRequest[T], log: AgentLog) -> T | None:
        logger = log.agent(request.agent)
        logger.emit(
            "llm", f"Calling {self._model} (Ollama)", f"{len(request.prompt):,} chars of input"
        )
        try:
            reply = _http_json(f"{self._host}/api/chat", self._timeout, self._payload(request))
            return request.schema.model_validate_json(reply["message"]["content"])
        # Boundary with a local server: connection errors, timeouts and invalid JSON fall back to
        # the deterministic rules. Recorded, not swallowed.
        except (OSError, KeyError, ValueError) as exc:
            logger.warning(
                f"Ollama failed: {type(exc).__name__} - using deterministic fallback",
                str(exc)[:ERROR_PREVIEW_CHARS],
            )
            return None

    def _payload(self, request: StructuredRequest) -> dict:
        return {
            "model": self._model,
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.prompt},
            ],
            "format": request.schema.model_json_schema(),
            "stream": False,
            "options": {"temperature": 0.0},
        }


def ollama_ready(host: str, model: str) -> bool:
    """True when the Ollama server answers and ``model`` has been pulled."""
    try:
        tags = _http_json(f"{host.rstrip('/')}/api/tags", OLLAMA_PROBE_TIMEOUT_SECONDS)
    except (OSError, ValueError):
        return False
    pulled = {entry["name"] for entry in tags.get("models", [])}
    return model in pulled or f"{model}:latest" in pulled


def _http_json(url: str, timeout: float, payload: dict | None = None) -> dict:
    """GET ``url`` (or POST ``payload`` as JSON) and decode the JSON reply."""
    body = None if payload is None else json.dumps(payload).encode()
    http_request = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(http_request, timeout=timeout) as response:
        return json.loads(response.read())

"""A small, provider-agnostic interface to the local language model (MED-28).

The rest of MedGuard talks to `LanguageModel` only, so the served model can be changed
in one place (Section 5, decision 4). `OllamaModel` is the implementation used in the
prototype: the model runs on the same machine, and no patient text leaves it (NFR-08).

The language model never decides which alerts exist (NFR-03). It is used for two jobs:
extraction of entities from a visit note (FR-17) and the wording of an explanation
for an alert that the rule engine has already produced (FR-32).
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

DEFAULT_URL = "http://127.0.0.1:11434"


class ModelError(RuntimeError):
    """The model server could not be reached or gave an unusable answer."""


@dataclass(frozen=True)
class Reply:
    """One answer of the model with the timings needed for the latency report."""

    text: str
    model: str
    wall_seconds: float
    # Reported by the server; zero when the server does not give them.
    load_seconds: float = 0.0
    prompt_tokens: int = 0
    prompt_seconds: float = 0.0
    output_tokens: int = 0
    output_seconds: float = 0.0

    @property
    def tokens_per_second(self) -> float:
        return self.output_tokens / self.output_seconds if self.output_seconds else 0.0

    def json(self) -> Any:
        """The answer parsed as JSON. Raises ModelError if it is not valid JSON."""
        try:
            return json.loads(self.text)
        except json.JSONDecodeError as error:
            raise ModelError(f"The model did not answer with JSON: {error}") from error


@dataclass(frozen=True)
class Embedding:
    vectors: list[list[float]]
    model: str
    wall_seconds: float

    @property
    def dimension(self) -> int:
        return len(self.vectors[0]) if self.vectors else 0


class LanguageModel(Protocol):
    def chat(
        self,
        prompt: str,
        *,
        system: str | None = None,
        schema: dict | None = None,
        temperature: float = 0.0,
        max_tokens: int = 512,
    ) -> Reply: ...

    def embed(self, texts: list[str]) -> Embedding: ...


@dataclass
class OllamaModel:
    """Calls a locally running Ollama server (https://github.com/ollama/ollama)."""

    model: str = field(default_factory=lambda: os.environ.get("LLM_MODEL", "qwen3.5:4b"))
    embed_model: str = field(default_factory=lambda: os.environ.get("EMBED_MODEL", "bge-m3"))
    url: str = field(default_factory=lambda: os.environ.get("OLLAMA_URL", DEFAULT_URL))
    timeout_seconds: float = 120.0
    # Context window asked from the server. Small enough for a 16 GB laptop (NFR-18).
    context_tokens: int = 4096
    transport: httpx.BaseTransport | None = None

    def _client(self) -> httpx.Client:
        return httpx.Client(
            base_url=self.url, timeout=self.timeout_seconds, transport=self.transport
        )

    def _post(self, path: str, body: dict) -> dict:
        try:
            with self._client() as client:
                response = client.post(path, json=body)
        except httpx.HTTPError as error:
            raise ModelError(f"Ollama is not reachable at {self.url}: {error}") from error
        if response.status_code != 200:
            raise ModelError(f"Ollama answered {response.status_code}: {response.text[:300]}")
        return response.json()

    def chat(
        self,
        prompt: str,
        *,
        system: str | None = None,
        schema: dict | None = None,
        temperature: float = 0.0,
        max_tokens: int = 512,
    ) -> Reply:
        messages = [{"role": "system", "content": system}] if system else []
        messages.append({"role": "user", "content": prompt})
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            # Thinking models would spend the time budget on hidden reasoning.
            "think": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
                "num_ctx": self.context_tokens,
                "seed": 42,
            },
        }
        if schema is not None:
            body["format"] = schema  # Ollama constrains the output to this JSON schema
        started = time.perf_counter()
        data = self._post("/api/chat", body)
        wall = time.perf_counter() - started
        return Reply(
            text=data.get("message", {}).get("content", ""),
            model=data.get("model", self.model),
            wall_seconds=wall,
            load_seconds=data.get("load_duration", 0) / 1e9,
            prompt_tokens=data.get("prompt_eval_count", 0),
            prompt_seconds=data.get("prompt_eval_duration", 0) / 1e9,
            output_tokens=data.get("eval_count", 0),
            output_seconds=data.get("eval_duration", 0) / 1e9,
        )

    def embed(self, texts: list[str]) -> Embedding:
        started = time.perf_counter()
        data = self._post("/api/embed", {"model": self.embed_model, "input": texts})
        return Embedding(
            vectors=data.get("embeddings", []),
            model=data.get("model", self.embed_model),
            wall_seconds=time.perf_counter() - started,
        )

    def installed_models(self) -> list[str]:
        try:
            with self._client() as client:
                response = client.get("/api/tags")
        except httpx.HTTPError as error:
            raise ModelError(f"Ollama is not reachable at {self.url}: {error}") from error
        return sorted(item["name"] for item in response.json().get("models", []))

    def server_version(self) -> str:
        try:
            with self._client() as client:
                return client.get("/api/version").json().get("version", "unknown")
        except (httpx.HTTPError, ValueError):
            return "unknown"

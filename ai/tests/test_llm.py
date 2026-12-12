"""Tests of the model client and the latency report against a fake Ollama server."""

import json
import math

import httpx
import pytest

from ai.bench import latency
from ai.bench.cases import ALERTS, NOTES
from ai.llm.client import ModelError, OllamaModel, check_local_url
from ai.llm.tasks import EXTRACTION_SCHEMA, validates

LOCAL = "http://127.0.0.1:11434"

GOOD_EXTRACTION = {
    "entities": [
        {
            "kind": "medication",
            "text": "омез",
            "dose": "20 мг",
            "frequency": "1 р/д",
            "negated": False,
        },
        {"kind": "allergy", "text": "аллергии", "dose": None, "frequency": None, "negated": True},
    ]
}


def fake_ollama(extraction=GOOD_EXTRACTION, explanation="Риск кровотечения.", seen=None):
    """A stand-in for the Ollama HTTP API with fixed timings."""

    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else {}
        if seen is not None:
            seen.append((request.url.path, body))
        if request.url.path == "/api/tags":
            names = ["qwen3.5:4b", "bge-m3:latest"]
            return httpx.Response(200, json={"models": [{"name": n} for n in names]})
        if request.url.path == "/api/version":
            return httpx.Response(200, json={"version": "0.0-test"})
        if request.url.path == "/api/ps":
            return httpx.Response(200, json={"models": [{"name": "qwen3.5:4b", "size": 4e9}]})
        if request.url.path == "/api/generate":
            if body.get("stream", True):  # like Ollama: lines of JSON unless told otherwise
                lines = '{"done": false}\n{"done": true}\n'
                return httpx.Response(200, text=lines)
            return httpx.Response(200, json={"done": True})
        if request.url.path == "/api/embed":
            return httpx.Response(
                200, json={"model": "bge-m3", "embeddings": [[0.1] * 1024] * len(body["input"])}
            )
        if request.url.path == "/api/chat":
            if "format" not in body:
                content = explanation
            elif isinstance(extraction, str):
                content = extraction
            else:
                content = json.dumps(extraction, ensure_ascii=False)
            return httpx.Response(
                200,
                json={
                    "model": body["model"],
                    "message": {"role": "assistant", "content": content},
                    "load_duration": 1_000_000_000,
                    "prompt_eval_count": 120,
                    "prompt_eval_duration": 200_000_000,
                    "eval_count": 50,
                    "eval_duration": 1_000_000_000,
                },
            )
        return httpx.Response(404, text="not found")

    return httpx.MockTransport(handle)


def test_chat_sends_the_schema_and_reads_the_timings():
    seen = []
    model = OllamaModel(model="qwen3.5:4b", transport=fake_ollama(seen=seen))

    reply = model.chat("текст", system="система", schema=EXTRACTION_SCHEMA)

    path, body = seen[0]
    assert path == "/api/chat"
    assert body["format"] == EXTRACTION_SCHEMA
    assert body["think"] is False and body["options"]["temperature"] == 0.0
    assert [m["role"] for m in body["messages"]] == ["system", "user"]
    assert reply.output_tokens == 50 and reply.tokens_per_second == pytest.approx(50.0)
    assert reply.load_seconds == pytest.approx(1.0)
    assert validates(reply.json())


def test_embeddings_report_their_dimension():
    embedding = OllamaModel(transport=fake_ollama()).embed(["a", "b"])

    assert embedding.dimension == 1024 and len(embedding.vectors) == 2


def test_an_unreachable_server_is_a_model_error():
    def refuse(request):
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(ModelError, match="not reachable"):
        OllamaModel(transport=httpx.MockTransport(refuse)).chat("x")


def test_a_non_json_answer_is_a_model_error():
    reply = OllamaModel(transport=fake_ollama(extraction="not json")).chat("x", schema={})
    with pytest.raises(ModelError):
        reply.json()


@pytest.mark.parametrize(
    "answer",
    [
        None,
        {"entities": "x"},
        {
            "entities": [
                {"kind": "drug", "text": "a", "dose": None, "frequency": None, "negated": False}
            ]
        },
        {
            "entities": [
                {
                    "kind": "medication",
                    "text": " ",
                    "dose": None,
                    "frequency": None,
                    "negated": False,
                }
            ]
        },
        {
            "entities": [
                {"kind": "medication", "text": "a", "dose": 5, "frequency": None, "negated": False}
            ]
        },
        {"entities": [], "extra": 1},
    ],
)
def test_the_schema_check_is_strict(answer):
    assert not validates(answer)


def test_percentile_uses_nearest_rank():
    values = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]
    assert latency.percentile(values, 0.5) == 5.0
    assert latency.percentile(values, 0.95) == 10.0


def test_the_report_measures_every_case_and_counts_expected_entities():
    result = latency.measure_model("qwen3.5:4b", LOCAL, 2, lambda _: None, fake_ollama())

    assert len(result.extraction_s) == 2 * len(NOTES)
    assert len(result.explanation_s) == 2 * len(ALERTS)
    assert result.schema_valid == result.schema_total == 2 * len(NOTES)
    # The fake always answers "омез", so only the note that expects it is found.
    assert result.expected_found == 1
    assert result.memory_gb == pytest.approx(4.0)

    text = latency.report(
        [result],
        latency.measure_embeddings("bge-m3", LOCAL, 1, fake_ollama()),
        {
            "date": "today",
            "machine": {"system": "Test", "cpu": "cpu"},
            "ollama": "0",
            "context": 4096,
        },
        2,
    )
    assert "| qwen3.5:4b |" in text and "dimension 1024" in text


def test_the_cold_start_unload_asks_for_a_single_answer():
    seen = []
    result = latency.measure_model("qwen3.5:4b", LOCAL, 1, lambda _: None, fake_ollama(seen=seen))

    unload = [body for path, body in seen if path == "/api/generate"]
    assert unload == [{"model": "qwen3.5:4b", "keep_alive": 0, "stream": False}]
    assert not math.isnan(result.cold_start_s)


def test_invalid_answers_are_counted_not_fatal():
    result = latency.measure_model(
        "qwen3.5:4b", LOCAL, 1, lambda _: None, fake_ollama(extraction={"entities": "x"})
    )

    assert result.schema_valid == 0 and result.schema_total == len(NOTES)
    assert result.error is None


def test_the_client_ignores_proxy_settings(monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.example:3128")
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example:3128")
    monkeypatch.delenv("NO_PROXY", raising=False)

    with OllamaModel(url=LOCAL)._client() as client:
        assert client.trust_env is False
        assert not client._mounts  # no proxy transport was set up from the environment


@pytest.mark.parametrize(
    "url", ["http://192.168.1.20:11434", "https://ollama.example.com", "http://ollama:11434"]
)
def test_a_model_url_outside_this_machine_is_refused(url):
    seen = []
    model = OllamaModel(url=url, transport=fake_ollama(seen=seen))

    with pytest.raises(ModelError, match="not local"):
        model.chat("заметка врача")
    assert seen == []  # nothing was sent


@pytest.mark.parametrize(
    "url",
    [LOCAL, "http://localhost:11434", "http://[::1]:11434", "http://host.docker.internal:11434"],
)
def test_local_model_urls_are_accepted(url):
    check_local_url(url)


def test_a_deliberately_added_host_is_accepted(monkeypatch):
    monkeypatch.setenv("OLLAMA_ALLOWED_HOSTS", "ollama, other")

    check_local_url("http://ollama:11434")


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="<html>proxy page</html>"),
        httpx.Response(200, json=["not", "an", "object"]),
        httpx.Response(200, json={"error": "model 'x' not found"}),
    ],
)
def test_an_unusable_answer_with_status_200_is_a_model_error(response):
    model = OllamaModel(url=LOCAL, transport=httpx.MockTransport(lambda request: response))

    with pytest.raises(ModelError):
        model.chat("x")


def test_calls_ask_the_server_to_keep_the_model_loaded():
    seen = []
    model = OllamaModel(url=LOCAL, keep_alive="30m", transport=fake_ollama(seen=seen))

    model.chat("x")
    model.embed(["a"])

    assert [body["keep_alive"] for _, body in seen] == ["30m", "30m"]


def failing_after(calls: int):
    """The fake server, but every chat call after the first `calls` ones fails."""
    inner, count = fake_ollama(), [0]

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/chat":
            count[0] += 1
            if count[0] > calls:
                return httpx.Response(500, text="out of memory")
        return inner.handle_request(request)

    return httpx.MockTransport(handle)


def test_an_error_after_some_runs_is_shown_and_fails_the_targets():
    result = latency.measure_model("qwen3.5:4b", LOCAL, 2, lambda _: None, failing_after(4))
    assert result.extraction_s and result.error and "out of memory" in result.error

    text = latency.report(
        [result],
        {"model": "bge-m3", "error": "skipped"},
        {"date": "today", "machine": {"system": "Test", "cpu": "cpu"}, "ollama": "0", "context": 1},
        2,
    )

    row = next(line for line in text.splitlines() if line.startswith("| qwen3.5:4b |"))
    assert row.endswith("| no |")
    assert "out of memory" in text

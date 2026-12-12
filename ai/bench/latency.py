"""Latency report of candidate local models (MED-28).

Run on the machine that will host the demo, with Ollama running:

    python -m ai.bench.latency --models qwen3.5:4b,gemma4:e4b-it-qat,llama3.1:8b

For every model it measures a cold start, then extraction of the invented visit notes
(FR-17, with the JSON schema) and the wording of rule explanations (FR-32), and the
embedding model on label passages. It writes a Markdown report and the raw numbers.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import statistics
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from ai.bench.cases import ALERTS, NOTES
from ai.llm.client import ModelError, OllamaModel
from ai.llm.tasks import (
    EXPLANATION_SYSTEM,
    EXTRACTION_SCHEMA,
    EXTRACTION_SYSTEM,
    explanation_prompt,
    extraction_prompt,
    validates,
)

# NFR-01: the model-written explanation within 10 s (95th percentile).
EXPLANATION_TARGET_S = 10.0
# Own working target for extraction while the doctor confirms entities (not in the SRS).
EXTRACTION_TARGET_S = 15.0


def percentile(values: list[float], share: float) -> float:
    """Nearest-rank percentile, the usual definition for small samples."""
    if not values:
        return math.nan
    ordered = sorted(values)
    rank = max(1, math.ceil(share * len(ordered)))
    return ordered[rank - 1]


def found(expected: str, entities: list[dict], kind: str) -> bool:
    wanted = expected.casefold()
    return any(
        e["kind"] == kind and not e["negated"] and wanted in e["text"].casefold() for e in entities
    )


@dataclass
class ModelResult:
    model: str
    cold_start_s: float = math.nan
    extraction_s: list[float] = field(default_factory=list)
    explanation_s: list[float] = field(default_factory=list)
    tokens_per_s: list[float] = field(default_factory=list)
    schema_valid: int = 0
    schema_total: int = 0
    expected_found: int = 0
    expected_total: int = 0
    memory_gb: float = math.nan
    error: str | None = None
    sample_explanation: str = ""

    def summary(self) -> dict:
        return {
            "model": self.model,
            "cold_start_s": self.cold_start_s,
            "extraction_p50_s": percentile(self.extraction_s, 0.5),
            "extraction_p95_s": percentile(self.extraction_s, 0.95),
            "explanation_p50_s": percentile(self.explanation_s, 0.5),
            "explanation_p95_s": percentile(self.explanation_s, 0.95),
            "tokens_per_s": statistics.mean(self.tokens_per_s) if self.tokens_per_s else math.nan,
            "schema_valid_share": self.schema_valid / self.schema_total
            if self.schema_total
            else math.nan,
            "expected_found_share": (
                self.expected_found / self.expected_total if self.expected_total else math.nan
            ),
            "memory_gb": self.memory_gb,
            "error": self.error,
        }


def loaded_memory_gb(client: OllamaModel, model: str) -> float:
    try:
        with client._client() as http:
            running = http.get("/api/ps").json().get("models", [])
    except Exception:  # noqa: BLE001 - the report works without this number
        return math.nan
    sizes = [item.get("size", 0) for item in running if item.get("name") == model]
    return sizes[0] / 1e9 if sizes else math.nan


def measure_model(model: str, url: str, runs: int, log, transport=None) -> ModelResult:
    client = OllamaModel(model=model, url=url, transport=transport)
    result = ModelResult(model=model)
    try:
        # Unload first so that the first call shows the real cold start. Without
        # "stream": false Ollama may answer in lines of JSON, which _post cannot read.
        client._post("/api/generate", {"model": model, "keep_alive": 0, "stream": False})
        first = client.chat("Ответь одним словом: готов?", max_tokens=8)
        result.cold_start_s = first.wall_seconds
        result.memory_gb = loaded_memory_gb(client, model)

        for run in range(runs):
            for note in NOTES:
                reply = client.chat(
                    extraction_prompt(note["text"]),
                    system=EXTRACTION_SYSTEM,
                    schema=EXTRACTION_SCHEMA,
                    max_tokens=600,
                )
                result.extraction_s.append(reply.wall_seconds)
                result.tokens_per_s.append(reply.tokens_per_second)
                result.schema_total += 1
                try:
                    answer = reply.json()
                except ModelError:
                    answer = None
                if validates(answer):
                    result.schema_valid += 1
                if run == 0:  # quality is deterministic (temperature 0), count it once
                    entities = answer["entities"] if validates(answer) else []
                    for kind in ("medication", "allergy"):
                        for expected in note["expect"][kind]:
                            result.expected_total += 1
                            result.expected_found += found(expected, entities, kind)
                log(f"  {model} extraction {note['id']} run {run + 1}: {reply.wall_seconds:.1f} s")

            for alert in ALERTS:
                reply = client.chat(
                    explanation_prompt(alert), system=EXPLANATION_SYSTEM, max_tokens=220
                )
                result.explanation_s.append(reply.wall_seconds)
                result.tokens_per_s.append(reply.tokens_per_second)
                if not result.sample_explanation:
                    result.sample_explanation = reply.text.strip()
                log(
                    f"  {model} explanation {alert['id']} run {run + 1}: {reply.wall_seconds:.1f} s"
                )
    except ModelError as error:
        result.error = str(error)
        log(f"  {model}: {error}")
    return result


def measure_embeddings(model: str, url: str, runs: int, transport=None) -> dict:
    client = OllamaModel(embed_model=model, url=url, transport=transport)
    passages = [alert["passage"] for alert in ALERTS] + [note["text"] for note in NOTES]
    times, dimension = [], 0
    try:
        for _ in range(runs + 1):
            reply = client.embed(passages)
            times.append(reply.wall_seconds)
            dimension = reply.dimension
    except ModelError as error:
        return {"model": model, "error": str(error)}
    warm = times[1:] or times
    return {
        "model": model,
        "dimension": dimension,
        "texts_per_call": len(passages),
        "cold_s": times[0],
        "warm_p50_s": percentile(warm, 0.5),
        "warm_per_text_ms": 1000 * statistics.mean(warm) / len(passages),
    }


def machine() -> dict:
    info = {"system": f"{platform.system()} {platform.release()}", "cpu": platform.machine()}
    try:
        if platform.system() == "Darwin":
            out = subprocess.run(
                ["sysctl", "-n", "hw.memsize", "machdep.cpu.brand_string"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.split("\n")
            info["ram_gb"] = round(int(out[0]) / 2**30)
            info["cpu"] = out[1].strip() or info["cpu"]
        else:
            pages = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
            info["ram_gb"] = round(pages / 2**30)
    except (OSError, ValueError, subprocess.SubprocessError, IndexError):
        pass
    return info


def fmt(value: float, digits: int = 1) -> str:
    return (
        "n/a"
        if value is None or (isinstance(value, float) and math.isnan(value))
        else f"{value:.{digits}f}"
    )


def report(results: list[ModelResult], embedding: dict, meta: dict, runs: int) -> str:
    lines = [
        "# Local language model: latency report (MED-28)",
        "",
        f"Measured {meta['date']} on {meta['machine'].get('cpu')} with "
        f"{meta['machine'].get('ram_gb', '?')} GB RAM ({meta['machine']['system']}), "
        f"Ollama {meta['ollama']}. {len(NOTES)} invented visit notes and {len(ALERTS)} "
        f"alerts, {runs} runs each, temperature 0, context {meta['context']} tokens.",
        "",
        f"Targets: explanation p95 <= {EXPLANATION_TARGET_S:g} s (NFR-01); extraction p95 <= "
        f"{EXTRACTION_TARGET_S:g} s (working target); extraction answers always valid "
        "against the schema (FR-17).",
        "",
        "| Model | Memory, GB | Cold start, s | Extraction p50 / p95, s | Explanation p50 / p95, s "
        "| Tokens/s | Valid JSON | Expected medicines and allergies found | Meets targets |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for result in results:
        s = result.summary()
        if result.error and not result.extraction_s:
            lines.append(f"| {result.model} | | | | | | | | error: {result.error[:80]} |")
            continue
        # A run that stopped on an error has fewer timings than planned; its percentiles
        # say nothing about the targets, so it never counts as meeting them.
        ok = (
            not result.error
            and s["explanation_p95_s"] <= EXPLANATION_TARGET_S
            and s["extraction_p95_s"] <= EXTRACTION_TARGET_S
            and s["schema_valid_share"] == 1.0
        )
        lines.append(
            f"| {result.model} | {fmt(s['memory_gb'])} | {fmt(s['cold_start_s'])} "
            f"| {fmt(s['extraction_p50_s'])} / {fmt(s['extraction_p95_s'])} "
            f"| {fmt(s['explanation_p50_s'])} / {fmt(s['explanation_p95_s'])} "
            f"| {fmt(s['tokens_per_s'], 0)} | {fmt(100 * s['schema_valid_share'], 0)} % "
            f"| {result.expected_found} of {result.expected_total} | {'yes' if ok else 'no'} |"
        )
    stopped = [result for result in results if result.error and result.extraction_s]
    if stopped:
        lines += ["", "Stopped on an error, so the row above shows only the calls before it:", ""]
        lines += [f"- {result.model}: {result.error[:300]}" for result in stopped]
    lines += ["", "## Embedding model", ""]
    if "error" in embedding:
        lines.append(f"{embedding['model']}: error {embedding['error']}")
    else:
        lines.append(
            f"{embedding['model']}: dimension {embedding['dimension']}, cold call "
            f"{fmt(embedding['cold_s'], 2)} s for {embedding['texts_per_call']} texts, warm "
            f"{fmt(embedding['warm_per_text_ms'], 0)} ms per text."
        )
    lines += ["", "## Sample explanations (alert A01)", ""]
    for result in results:
        if result.sample_explanation:
            lines += [f"**{result.model}**", "", f"> {result.sample_explanation}", ""]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Latency report of local models (MED-28)")
    parser.add_argument("--models", default="qwen3.5:4b,gemma4:e4b-it-qat,llama3.1:8b")
    parser.add_argument("--embed-model", default="bge-m3")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--url", default=None, help="Ollama URL, default OLLAMA_URL or localhost")
    parser.add_argument("--out", default="docs/llm/latency-report")
    args = parser.parse_args(argv)

    probe = OllamaModel(url=args.url) if args.url else OllamaModel()
    url = probe.url
    try:
        installed = probe.installed_models()
    except ModelError as error:
        print(error, file=sys.stderr)
        print("Start Ollama first (the Ollama app, or `ollama serve`).", file=sys.stderr)
        return 2
    models = [m.strip() for m in args.models.split(",") if m.strip()]
    missing = [
        m
        for m in [*models, args.embed_model]
        if m not in installed and f"{m}:latest" not in installed
    ]
    if missing:
        print(
            "Pull these models first:\n" + "\n".join(f"  ollama pull {m}" for m in missing),
            file=sys.stderr,
        )
        return 2

    meta = {
        "date": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "machine": machine(),
        "ollama": probe.server_version(),
        "context": probe.context_tokens,
    }
    print(f"Ollama {meta['ollama']} at {url}; machine {meta['machine']}")
    results = []
    for model in models:
        print(f"Measuring {model} ...")
        results.append(measure_model(model, url, args.runs, print))
    print(f"Measuring embeddings with {args.embed_model} ...")
    embedding = measure_embeddings(args.embed_model, url, args.runs)

    text = report(results, embedding, meta, args.runs)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".md").write_text(text, encoding="utf-8")
    raw = {
        "meta": meta,
        "models": [asdict(r) | {"summary": r.summary()} for r in results],
        "embedding": embedding,
    }
    out.with_suffix(".json").write_text(
        json.dumps(raw, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    print("\n" + text)
    print(f"Written {out.with_suffix('.md')} and {out.with_suffix('.json')}")
    failed = [f"{r.model}: {r.error}" for r in results if r.error]
    if "error" in embedding:
        failed.append(f"{embedding['model']}: {embedding['error']}")
    if failed:
        print("Some measurements stopped on an error:\n" + "\n".join(failed), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

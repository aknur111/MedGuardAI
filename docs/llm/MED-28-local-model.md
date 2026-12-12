# Local language model: setup, choice and latency (MED-28)

Task: [MED-28](https://medguard.youtrack.cloud/issue/MED-28). Requirements: FR-17, FR-32, NFR-01, NFR-03, NFR-08, NFR-18. Decision 4 of Section 5 (provider-agnostic interface, locally served model).

## What the model is for

The model never decides which alerts exist (NFR-03); the rule engine does. It has two jobs:

1. **Extraction** (FR-17, MED-34): turn a free-text visit note into conditions, allergies, medicines with dose and frequency, and observations, as JSON that always validates against a fixed schema. The doctor confirms every entity before it is used (FR-18).
2. **Explanation** (FR-32, MED-33): word an alert that the engine already produced, using only the rule and a retrieved label passage, in two or three Russian sentences, within 10 s at the 95th percentile (NFR-01).

A separate **embedding model** turns label passages into vectors for retrieval (MED-29, MED-33).

## Constraints for the choice

- Runs locally; no patient text leaves the machine (NFR-08).
- The whole system starts on a laptop with 16 GB RAM (NFR-18). With PostgreSQL, the API, the frontend and the operating system, about 7 GB are left for the model, so the candidates are 4 to 9 billion parameter models in 4-bit form.
- Good Russian, because notes and explanations are in Russian; brand names and abbreviations are common.
- Supports constrained JSON output (Ollama `format` with a JSON schema) for FR-17.

## Candidates

| Model (Ollama tag) | Why it is a candidate |
|---|---|
| `qwen3.5:4b` | Small multilingual model with strong Russian; fits even an 8 GB laptop. |
| `qwen3.5:9b` | Larger model of the same family; better quality if it fits the memory budget. |
| `gemma4:e4b-it-qat` | Quantisation-aware 4B model, suggested for 16 GB Macs. |
| `llama3.1:8b` | Widely used baseline for comparison. |

Embedding model: `bge-m3` (multilingual, 1024 dimensions, long inputs). Its dimension fixes `label_chunks.embedding` as `vector(1024)` for MED-29.

The list is a starting point; any Ollama tag can be passed to the script below.

## Setup

**macOS (recommended for the demo laptop).** Install the Ollama app from ollama.com and start it; it uses the Apple GPU through Metal. Ollama inside Docker on a Mac cannot use the GPU and is several times slower, so on a Mac the model runs natively and the API reaches it at `http://host.docker.internal:11434`.

```bash
ollama pull qwen3.5:4b
ollama pull gemma4:e4b-it-qat
ollama pull llama3.1:8b
ollama pull bge-m3
```

**Linux.** Either install Ollama natively, or run `docker run -d -p 127.0.0.1:11434:11434 -v ollama:/root/.ollama --name ollama ollama/ollama` and pull the same models with `docker exec ollama ollama pull ...`.

Settings read by `ai/llm/client.py`: `OLLAMA_URL` (default `http://127.0.0.1:11434`), `LLM_MODEL`, `EMBED_MODEL`, `OLLAMA_KEEP_ALIVE` (default `30m`: how long the model stays loaded after a call, so the cold start does not come back after a few idle minutes) and `OLLAMA_ALLOWED_HOSTS`.

The client only talks to this machine (NFR-08). It ignores `HTTP_PROXY` and similar settings, and it refuses an `OLLAMA_URL` whose host is not `127.0.0.1`, `localhost`, `::1` or `host.docker.internal`. Add a host to `OLLAMA_ALLOWED_HOSTS` (comma-separated) only for a setup where that host is still local, such as a Compose service. An answer with status 200 that is not a JSON object, or that carries an `error`, is a `ModelError`.

## Measuring

From the repository root:

```bash
python3.12 -m venv ai/.venv && ai/.venv/bin/pip install -r ai/requirements-dev.txt
ai/.venv/bin/python -m ai.bench.latency --models qwen3.5:4b,gemma4:e4b-it-qat,llama3.1:8b --runs 3
```

The script unloads each model, measures the cold start, then runs 8 invented visit notes through extraction and 4 alerts through explanation, three times, at temperature 0 with a 4096-token context. It writes `docs/llm/latency-report.md` and the raw numbers in `docs/llm/latency-report.json`. Close other heavy programs while it runs.

Columns of the report:

- **Memory**: what Ollama reports for the loaded model.
- **Cold start**: first answer after loading; happens once after the server starts.
- **Extraction / Explanation p50 / p95**: wall time per call as the API will see it.
- **Valid JSON**: share of extraction answers that pass the strict schema check; must be 100 % (FR-17).
- **Expected found**: how many of the 19 medicines and allergies written into the notes appear in the answer. A rough quality signal only; the real evaluation is in Section 9 and MED-34.

Tests of the client and the report run without Ollama: `cd ai && .venv/bin/pytest && .venv/bin/ruff check .`

## Results and decision

Full numbers: [latency-report.md](latency-report.md). Measured on Google Colab with a Tesla T4 GPU. The numbers compare the models fairly with each other; the absolute times on the demo laptop were measured with the same command on 12 December 2026 ([latency-report-m4.md](latency-report-m4.md), Apple M4, 16 GB, Ollama 0.40.21): extraction p50 / p95 11.0 / 14.2 s, explanation 3.0 / 3.3 s, cold start 7.6 s, 4.1 GB, valid JSON 100 %. Both targets are met on the laptop (NFR-01, NFR-18). It found 12 of 19 expected medicines and allergies in the 8 short benchmark notes, against 16 on Colab: Ollama on the Mac runs the model on MLX, not llama.cpp. The 80 annotated notes of `docs/eval/extraction-seed2031.md` (branch MED-34), also run on the laptop, give F1 0.97 for medicines and 1.00 for allergies.

| Model | Extraction p95 | Explanation p95 | Valid JSON | Expected entities found | Memory |
|---|---|---|---|---|---|
| **qwen3.5:4b** | 7.3 s | 2.2 s | 100 % | 16 of 19 | 3.1 GB |
| gemma4:e4b-it-qat | 7.6 s | 1.9 s | 100 % | 10 of 19 | 3.1 GB |
| llama3.1:8b | 13.1 s | 3.3 s | 75 % | 11 of 19 | 5.3 GB |

| | |
|---|---|
| Machine | Google Colab, NVIDIA Tesla T4 15 GB, 13 GB RAM, Ollama 0.40.21 |
| Chosen model | `qwen3.5:4b` (`LLM_MODEL=qwen3.5:4b`) |
| Why | Best extraction quality of the three (16 of 19 expected medicines and allergies), always valid JSON, well inside both time targets, and a small memory footprint (3.1 GB), which leaves room for the rest of the system on a 16 GB laptop. Gemma 4 is as fast but missed more entities; Llama 3.1 broke the JSON schema in a quarter of the answers and is the slowest. |
| Explanation p95 vs 10 s | 2.2 s, target met with a wide margin (NFR-01) |
| Extraction p95 | 7.3 s, within the 15 s working target |
| Valid JSON | 100 % (24 of 24 answers) |
| Embedding model | `bge-m3`, 1024 dimensions, about 17 ms per passage once loaded; fixes `label_chunks.embedding` as `vector(1024)` for MED-29 |
| Cold start | 20.5 s for the language model and about 49 s for the embedding model after the server starts. The API should keep both loaded (`keep_alive`) and warm them up at start-up, so that no doctor waits for a cold start. |
| Fallback if the model is slow or down | The explanation is replaced by the plain rule text (FR-32); extraction suggestions are skipped and the doctor enters entities by hand. The alerts do not change (NFR-03). |

Observations for MED-33 and MED-34:

- The quality column is a rough signal on 8 notes, not the evaluation of Section 9. The missed entities have not been analysed one by one yet; MED-34 should log them and add few-shot examples for the typical misses.
- The first extraction request after loading a model once took several minutes in Colab; later requests were normal. Requests should have a timeout (the client uses 120 s) and the API should warm the model up at start-up.
- `think` is switched off: with reasoning on, the Qwen and Gemma models spend most of the time budget on hidden reasoning.

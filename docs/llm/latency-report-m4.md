# Local language model: latency report (MED-28)

Measured 2026-12-12 14:03 UTC on Apple M4 with 16 GB RAM (Darwin 25.5.0), Ollama 0.40.21. 8 invented visit notes and 4 alerts, 3 runs each, temperature 0, context 4096 tokens.

Targets: explanation p95 <= 10 s (NFR-01); extraction p95 <= 15 s (working target); extraction answers always valid against the schema (FR-17).

| Model | Memory, GB | Cold start, s | Extraction p50 / p95, s | Explanation p50 / p95, s | Tokens/s | Valid JSON | Expected medicines and allergies found | Meets targets |
|---|---|---|---|---|---|---|---|---|
| qwen3.5:4b | 4.1 | 7.6 | 11.0 / 14.2 | 3.0 / 3.3 | 28 | 100 % | 12 of 19 | yes |

## Embedding model

bge-m3: dimension 1024, cold call 6.54 s for 12 texts, warm 26 ms per text.

## Sample explanations (alert A01)

**qwen3.5:4b**

> Сочетание ибупрофена с варфарином резко повышает риск опасного внутреннего кровотечения из-за повреждения слизистой желудка и нарушения свертываемости крови. Необходимо немедленно отменить НПВС и заменить его на парацетамол, а также срочно проверить уровень INR у пациента.


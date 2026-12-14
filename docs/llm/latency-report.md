# Local language model: latency report (MED-28)

Measured 2026-12-05 20:29 UTC on Google Colab with an NVIDIA Tesla T4 (15 GB) GPU, 13 GB RAM (Linux 6.6.159+), Ollama 0.40.21. 8 invented visit notes and 4 alerts, 3 runs each, temperature 0, context 4096 tokens.

Targets: explanation p95 <= 10 s (NFR-01); extraction p95 <= 15 s (working target); extraction answers always valid against the schema (FR-17).

| Model | Memory, GB | Cold start, s | Extraction p50 / p95, s | Explanation p50 / p95, s | Tokens/s | Valid JSON | Expected medicines and allergies found | Meets targets |
|---|---|---|---|---|---|---|---|---|
| qwen3.5:4b | 3.1 | 20.5 | 5.9 / 7.3 | 1.6 / 2.2 | 47 | 100 % | 16 of 19 | yes |
| gemma4:e4b-it-qat | 3.1 | 72.1 | 4.3 / 7.6 | 1.3 / 1.9 | 44 | 100 % | 10 of 19 | yes |
| llama3.1:8b | 5.3 | 44.6 | 11.1 / 13.1 | 2.7 / 3.3 | 25 | 75 % | 11 of 19 | no |

## Embedding model

bge-m3: dimension 1024, cold call 48.68 s for 12 texts, warm 17 ms per text.

## Sample explanations (alert A01)

**qwen3.5:4b**

> Сочетание ибупрофена с варфарином критически повышает риск тяжелого кровотечения из-за прямого повреждения слизистой желудка и нарушения свертываемости крови. Необходимо немедленно заменить НПВС на парацетамол, а также пристально следить за уровнем МНО и любыми признаками кровопотери у пациента.

**gemma4:e4b-it-qat**

> Совместное применение ибупрофена и варфарина опасно из-за повышенного риска кровотечений, так как НПВС могут усугублять действие варфарина. Необходимо заменить ибупрофен на другой препарат, например, парацетамол, и внимательно следить за показателями МНО и признаками кровотечения.

**llama3.1:8b**

> Пациенту противопоказано принимать ибупрофен из-за риска кровотечения, поскольку он может повлиять на функцию тромбоцитов и повредить слизистую желудка. Чтобы решить эту проблему, можно заменить ибупрофен на парацетамол.

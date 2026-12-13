# Extraction evaluation (MED-34)

2026-12-06 13:27 UTC: model qwen3.5:4b, 20 dev notes (seed 2026, 100 generated), Colab T4 16 GB.

| Kind | Precision | Recall | F1 | TP | FP | FN |
|---|---|---|---|---|---|---|
| medication | 1.00 | 0.98 | 0.99 | 42 | 0 | 1 |
| allergy | 1.00 | 1.00 | 1.00 | 12 | 0 | 0 |
| condition | 1.00 | 1.00 | 1.00 | 31 | 0 | 0 |
| observation | 1.00 | 0.97 | 0.98 | 29 | 0 | 1 |

Valid JSON: 100 % of 20 answers (0 notes got no answer: timeout or model not reachable; their entities count as missed). Latency per note: median 5.2 s, p95 8.2 s.

FR-17 (F1 >= 0.8 for medicines and allergies, always valid JSON): **met**.

## Errors

| Note | Missed | Wrong |
|---|---|---|
| N008 | medication: Нурофен |  |
| N009 | observation: ЧСС 80 |  |

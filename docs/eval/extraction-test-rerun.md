# Extraction evaluation (MED-34): second run on the test notes

Not a held-out result. The current prompt was written after the errors of the first test
run had been seen, and one of its examples ("На спиронолактон одышка") is a phrase of test
note N027. The held-out figures are those of the first run, in `extraction-report.md`.

2026-12-06 13:33 UTC: model qwen3.5:4b, 80 test notes (seed 2026, 100 generated), Colab T4 16 GB.

| Kind | Precision | Recall | F1 | TP | FP | FN |
|---|---|---|---|---|---|---|
| medication | 1.00 | 0.97 | 0.98 | 151 | 0 | 5 |
| allergy | 1.00 | 1.00 | 1.00 | 41 | 0 | 0 |
| condition | 0.98 | 1.00 | 0.99 | 116 | 2 | 0 |
| observation | 0.99 | 0.92 | 0.95 | 109 | 1 | 10 |

Valid JSON: 100 % of 80 answers (0 notes got no answer: timeout or model not reachable; their entities count as missed). Latency per note: median 4.8 s, p95 6.6 s.

FR-17 (F1 >= 0.8 for medicines and allergies, always valid JSON): **met**.

## Errors

| Note | Missed | Wrong |
|---|---|---|
| N021 | observation: ЧСС 64 |  |
| N034 | medication: Диклофенак | observation: Диклофенак 50 мг утром |
| N035 | medication: Эутирокс |  |
| N036 | observation: АД 128/71 |  |
| N037 | observation: ЧСС 69 |  |
| N052 | observation: АД 156/73 |  |
| N055 | observation: АД 147/99 |  |
| N060 | medication: Сертралин |  |
| N063 | observation: ЧСС 99 |  |
| N066 |  | condition: Жалобы на головную боль 3 дня |
| N071 | observation: ЧСС 83 |  |
| N074 |  | condition: Беспокоит изжога после еды |
| N077 | medication: диклофенак |  |
| N086 | observation: ЧСС 103 |  |
| N090 | medication: Напроксен |  |
| N091 | observation: ЧСС 60 |  |
| N097 | observation: АД 126/75 |  |

# Extraction evaluation (MED-34)

2026-12-06 08:31 UTC: model qwen3.5:4b, 20 dev notes (seed 2026, 100 generated), Colab T4 16 GB.

| Kind | Precision | Recall | F1 | TP | FP | FN |
|---|---|---|---|---|---|---|
| medication | 1.00 | 1.00 | 1.00 | 43 | 0 | 0 |
| allergy | 1.00 | 0.92 | 0.96 | 11 | 0 | 1 |
| condition | 0.78 | 1.00 | 0.87 | 31 | 9 | 0 |
| observation | 1.00 | 1.00 | 1.00 | 30 | 0 | 0 |

Valid JSON: 100 % of 20 answers (0 notes got no answer: timeout or model not reachable; their entities count as missed). Latency per note: median 5.5 s, p95 7.0 s.

FR-17 (F1 >= 0.8 for medicines and allergies, always valid JSON): **met**.

## Errors

| Note | Missed | Wrong |
|---|---|---|
| N003 | | condition: Жалобы на сердцебиение при нагрузке |
| N005 | allergy: ривароксабан | condition: боль в коленях при ходьбе |
| N006 | | condition: Жалобы на сердцебиение при нагрузке |
| N007 | | condition: изжога после еды |
| N010 | | condition: кашель; condition: заложенность носа |
| N011 | | condition: Жалобы на сердцебиение при нагрузке |
| N015 | | condition: Жалобы на кашель и заложенность носа |
| N018 | | condition: изжога |

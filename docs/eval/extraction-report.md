# Extraction evaluation (MED-34): held-out test set

First run of the 80 test notes, before any test error had been seen. The later run with
the current prompt is in `extraction-test-rerun.md` and is not held-out.

2026-12-06 08:29 UTC: model qwen3.5:4b, 80 test notes (seed 2026, 100 generated), Colab T4 16 GB.

| Kind | Precision | Recall | F1 | TP | FP | FN |
|---|---|---|---|---|---|---|
| medication | 0.99 | 0.99 | 0.99 | 154 | 1 | 2 |
| allergy | 1.00 | 0.88 | 0.94 | 36 | 0 | 5 |
| condition | 0.70 | 0.97 | 0.81 | 112 | 48 | 4 |
| observation | 0.98 | 0.99 | 0.98 | 118 | 3 | 1 |

Valid JSON: 100 % of 80 answers (0 notes got no answer: timeout or model not reachable; their entities count as missed). Latency per note: median 5.4 s, p95 7.3 s.

FR-17 (F1 >= 0.8 for medicines and allergies, always valid JSON): **met**.

## Errors

| Note | Missed | Wrong |
|---|---|---|
| N024 | | condition: кашель; condition: заложенность носа |
| N027 | allergy: спиронолактон | condition: Жалобы на боль в коленях при ходьбе |
| N028 | | condition: изжога после еды |
| N029 | | condition: боль в коленях при ходьбе |
| N030 | condition: БА | |
| N032 | | condition: Головная боль |
| N033 | | condition: Жалобы на сердцебиение при нагрузке |
| N035 | condition: БА | |
| N037 | medication: Финлепсин | condition: Жалобы на кашель и заложенность носа |
| N039 | allergy: сертралин | |
| N040 | | condition: изжога после еды |
| N041 | | condition: боль в коленях при ходьбе |
| N042 | | condition: Жалобы на сердцебиение при нагрузке |
| N043 | | condition: головная боль |
| N044 | allergy: апиксабан | condition: Жалобы на головную боль 3 дня; condition: отёк Квинке |
| N045 | | condition: кашель; condition: заложенность носа |
| N047 | | condition: изжога после еды |
| N048 | | condition: кашель и заложенность носа |
| N053 | | condition: кашель и заложенность носа |
| N057 | | condition: Головная боль; condition: отёк Квинке |
| N058 | | condition: кашель и заложенность носа |
| N060 | observation: t 37,6 | condition: головная боль |
| N061 | | condition: Беспокоит изжога после еды |
| N062 | | condition: Жалобы на слабость, плохой сон |
| N065 | | condition: Жалобы на кашель и заложенность носа |
| N066 | | condition: головная боль |
| N068 | | condition: головная боль |
| N071 | | condition: головная боль |
| N072 | medication: Зиртек | |
| N073 | condition: БА | condition: Жалобы на сердцебиение при нагрузке; observation: БА |
| N074 | | condition: Беспокоит изжога после еды |
| N075 | | condition: изжога |
| N077 | | condition: Жалобы на сердцебиение при нагрузке |
| N078 | | condition: головная боль |
| N080 | | condition: Беспокоит изжога после еды |
| N081 | | condition: боль в коленях при ходьбе |
| N082 | | condition: кашель и заложенность носа |
| N083 | | condition: кашель; condition: заложенность носа |
| N085 | allergy: спиронолактон | condition: кашель и заложенность носа; condition: отёк Квинке; medication: спиронолактон |
| N086 | | condition: изжога после еды |
| N089 | | condition: Головная боль |
| N090 | condition: БА | condition: кашель и заложенность носа; observation: БА |
| N091 | | condition: изжога после еды |
| N093 | | condition: изжога после еды |
| N094 | allergy: валсартан | |
| N095 | | condition: боль в коленях при ходьбе |
| N097 | | observation: Жалобы на сердцебиение при нагрузке |
| N098 | | condition: Жалобы на слабость, плохой сон |

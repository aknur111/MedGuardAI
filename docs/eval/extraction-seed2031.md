# Extraction evaluation (MED-34): new held-out notes, seed 2031

Held-out result of the current prompt: 80 test notes of a new seed that were not looked at while the prompt was written. Run on the demo laptop.

2026-12-12 14:20 UTC: model qwen3.5:4b, 80 test notes (seed 2031, 100 generated), MacBook Air, Apple M4, 16 GB RAM, macOS 26.5.1, Ollama 0.40.21.

| Kind | Precision | Recall | F1 | TP | FP | FN |
|---|---|---|---|---|---|---|
| medication | 1.00 | 0.94 | 0.97 | 155 | 0 | 10 |
| allergy | 1.00 | 1.00 | 1.00 | 34 | 0 | 0 |
| condition | 0.97 | 0.98 | 0.97 | 121 | 4 | 3 |
| observation | 1.00 | 0.88 | 0.93 | 107 | 0 | 15 |

Valid JSON: 100 % of 80 answers (0 notes got no answer: timeout or model not reachable; their entities count as missed). Latency per note: median 9.1 s, p95 13.8 s.

FR-17 (F1 >= 0.8 for medicines and allergies, always valid JSON): **met**.

## Errors

| Note | Missed | Wrong |
|---|---|---|
| N021 | observation: ЧСС 76 |  |
| N022 | observation: SpO2 90% |  |
| N034 | observation: ЧСС 75 |  |
| N035 | observation: ЧСС 102 |  |
| N041 | medication: Метформин; observation: t 37,6 |  |
| N042 | observation: ЧСС 88 |  |
| N044 | medication: Ибупрофен |  |
| N048 | observation: ЧСС 61 |  |
| N052 | condition: Хр. гастрит | condition: кашель; condition: заложенность носа; condition: гастрит |
| N055 | medication: Диротон |  |
| N060 | medication: Левотироксин |  |
| N061 | condition: Сердечная недостаточность |  |
| N062 | observation: ЧСС 70 |  |
| N066 | medication: Аторвастатин |  |
| N068 | observation: ЧСС 71 |  |
| N069 | observation: SpO2 95% |  |
| N070 | medication: Спиронолактон |  |
| N073 | medication: Омез |  |
| N075 | observation: t 37,1; observation: t 37,7 |  |
| N076 | observation: АД 110/79 |  |
| N078 | medication: Верошпирон |  |
| N081 | condition: Тревожное расстройство |  |
| N085 | medication: Диклофенак; observation: t 37,0 |  |
| N086 | medication: Парацетамол | condition: сердцебиение при нагрузке |
| N095 | observation: АД 119/92 |  |

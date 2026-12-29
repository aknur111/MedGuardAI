"""The two jobs MedGuard gives the language model, with their prompts and output schema.

These are first versions for the latency measurement of MED-28. The extraction
(MED-34) and the explanation with retrieval (MED-33) will refine them; the shape of the
output stays the same so the measurement remains comparable.
"""

ENTITY_KINDS = ["condition", "allergy", "medication", "observation"]

# FR-17: a fixed structure that the answer must always validate against.
EXTRACTION_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "entities": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": ENTITY_KINDS},
                    "text": {"type": "string"},
                    "dose": {"type": ["string", "null"]},
                    "frequency": {"type": ["string", "null"]},
                    "negated": {"type": "boolean"},
                },
                "required": ["kind", "text", "dose", "frequency", "negated"],
            },
        }
    },
    "required": ["entities"],
}

EXTRACTION_SYSTEM = (
    "Ты помощник врача. Из текста приёма выпиши диагнозы и хронические заболевания "
    "(condition), аллергии (allergy), лекарства с дозой и кратностью (medication) и "
    "важные наблюдения (observation). Пиши только то, что есть в тексте, ничего не "
    "добавляй. Если что-то отрицается (например, «аллергии отрицает»), поставь "
    "negated: true. Если доза или кратность не указаны, ставь null. Ответ только JSON."
)

EXPLANATION_SYSTEM = (
    "Ты объясняешь врачу предупреждение системы проверки лекарств. Решение о "
    "предупреждении уже принято правилом; не меняй его уровень, не добавляй новых "
    "рисков и не убирай этот. Опирайся только на правило и фрагмент инструкции ниже. "
    "Напиши 2-3 коротких предложения по-русски: почему это опасно для этого пациента "
    "и что можно сделать."
)


def extraction_prompt(note: str) -> str:
    return f"Текст приёма:\n{note.strip()}"


def explanation_prompt(alert: dict) -> str:
    return (
        f"Предлагаемое лекарство: {alert['proposed']}\n"
        f"Конфликт с: {alert['conflicting']}\n"
        f"Уровень: {alert['level']}\n"
        f"Фактор пациента: {alert['patient_factor']}\n"
        f"Правило: {alert['mechanism']}\n"
        f"Рекомендация правила: {alert['recommendation']}\n"
        f"Фрагмент инструкции ({alert['source']}): {alert['passage']}"
    )


def validates(answer: object) -> bool:
    """A strict check of the extraction answer against EXTRACTION_SCHEMA."""
    if not isinstance(answer, dict) or set(answer) != {"entities"}:
        return False
    entities = answer["entities"]
    if not isinstance(entities, list):
        return False
    for item in entities:
        if not isinstance(item, dict):
            return False
        if set(item) != {"kind", "text", "dose", "frequency", "negated"}:
            return False
        if item["kind"] not in ENTITY_KINDS or not isinstance(item["text"], str):
            return False
        if not item["text"].strip() or not isinstance(item["negated"], bool):
            return False
        if any(
            item[key] is not None and not isinstance(item[key], str)
            for key in ("dose", "frequency")
        ):
            return False
    return True

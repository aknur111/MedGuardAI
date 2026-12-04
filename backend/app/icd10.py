"""ICD-10 codes with Russian display names (FR-08).

A subset: the diagnoses of the synthetic data and those named by the curated
contraindication rules. The full classification can replace it later.
"""

import re

CODE_PATTERN = r"^[A-Z][0-9]{2}(\.[0-9]{1,2})?$"

NAMES: dict[str, str] = {
    "B27": "Инфекционный мононуклеоз",
    "E03.9": "Гипотиреоз",
    "E05": "Тиреотоксикоз",
    "E11.9": "Сахарный диабет 2 типа",
    "E78.5": "Гиперлипидемия",
    "E87.5": "Гиперкалиемия",
    "F31": "Биполярное аффективное расстройство",
    "F41.1": "Тревожное расстройство",
    "G40": "Эпилепсия",
    "G40.9": "Эпилепсия",
    "G70.0": "Миастения gravis",
    "I10": "Артериальная гипертензия",
    "I21": "Острый инфаркт миокарда",
    "I25": "Хроническая ишемическая болезнь сердца",
    "I44": "Предсердно-желудочковая блокада",
    "I48": "Фибрилляция и трепетание предсердий",
    "I48.9": "Фибрилляция предсердий",
    "I50": "Сердечная недостаточность",
    "I50.9": "Сердечная недостаточность",
    "I61": "Внутримозговое кровоизлияние",
    "I63": "Инфаркт мозга",
    "J30.4": "Аллергический ринит",
    "J45": "Астма",
    "J45.9": "Бронхиальная астма",
    "K25": "Язва желудка",
    "K26": "Язва двенадцатиперстной кишки",
    "K29": "Гастрит и дуоденит",
    "K29.5": "Хронический гастрит",
    "K70": "Алкогольная болезнь печени",
    "K72": "Печёночная недостаточность",
    "K74": "Фиброз и цирроз печени",
    "M17.9": "Гонартроз",
    "N18": "Хроническая болезнь почек",
    "T78.3": "Ангионевротический отёк",
}


def name_of(code: str | None) -> str | None:
    """The name of the code, or of its category (K25.4 is shown as K25)."""
    if not code:
        return None
    return NAMES.get(code) or NAMES.get(code.partition(".")[0])


def _plain(text: str) -> str:
    return text.casefold().replace("ё", "е")


def search(query: str, limit: int = 20) -> list[tuple[str, str]]:
    """By the beginning of the code or by a part of the name."""
    wanted = _plain(query.strip())
    if not wanted:
        return []
    by_code = re.compile(re.escape(wanted))
    found = [
        (code, name)
        for code, name in NAMES.items()
        if by_code.match(code.casefold()) or wanted in _plain(name)
    ]
    return sorted(found)[:limit]

"""ICD-10 codes with Russian display names (FR-08).

A subset: the diagnoses of the synthetic data, those named by the curated
contraindication rules and common outpatient diagnoses. The full classification can
replace it later.
"""

import re

CODE_PATTERN = r"^[A-Z][0-9]{2}(\.[0-9]{1,2})?$"

NAMES: dict[str, str] = {
    "B27": "Инфекционный мононуклеоз",
    "D50.9": "Железодефицитная анемия",
    "E03.9": "Гипотиреоз",
    "E05": "Тиреотоксикоз",
    "E11.9": "Сахарный диабет 2 типа",
    "E66.9": "Ожирение",
    "E78.5": "Гиперлипидемия",
    "E87.5": "Гиперкалиемия",
    "F31": "Биполярное аффективное расстройство",
    "F41.1": "Тревожное расстройство",
    "G40": "Эпилепсия",
    "G40.9": "Эпилепсия",
    "G43.9": "Мигрень",
    "G70.0": "Миастения gravis",
    "H66.9": "Средний отит",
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
    "J01.9": "Острый синусит",
    "J02.9": "Острый фарингит",
    "J03.9": "Острый тонзиллит",
    "J06.9": "Острая инфекция верхних дыхательных путей",
    "J18.9": "Пневмония",
    "J20.9": "Острый бронхит",
    "J30.4": "Аллергический ринит",
    "J35.0": "Хронический тонзиллит",
    "J42": "Хронический бронхит",
    "J45": "Астма",
    "J45.9": "Бронхиальная астма",
    "K21.9": "Гастроэзофагеальная рефлюксная болезнь",
    "K25": "Язва желудка",
    "K26": "Язва двенадцатиперстной кишки",
    "K29": "Гастрит и дуоденит",
    "K29.5": "Хронический гастрит",
    "K70": "Алкогольная болезнь печени",
    "K72": "Печёночная недостаточность",
    "K74": "Фиброз и цирроз печени",
    "L20.9": "Атопический дерматит",
    "M17.9": "Гонартроз",
    "N18": "Хроническая болезнь почек",
    "N30.9": "Цистит",
    "T78.3": "Ангионевротический отёк",
}


# Short forms and abbreviations doctors write, matched as whole words (so "аг" is not
# found inside "диагноз"). The longest match wins, so "хронический тонзиллит" is J35.0
# and not the acute J03.9 that "тонзиллит" alone gives.
ALIASES: dict[str, str] = {
    "аг": "I10",
    "гипертоническая болезнь": "I10",
    "ибс": "I25",
    "хбп": "N18",
    "ба": "J45.9",
    "астма": "J45.9",
    "сд 2": "E11.9",
    "сд2": "E11.9",
    "сахарный диабет 2": "E11.9",
    "фп": "I48.9",
    "хсн": "I50.9",
    "гастрит": "K29",
    "хр гастрит": "K29.5",
    "гэрб": "K21.9",
    "орви": "J06.9",
    "ангина": "J03.9",
    "тонзиллит": "J03.9",
    "фарингит": "J02.9",
    "бронхит": "J20.9",
    "синусит": "J01.9",
    "гайморит": "J01.9",
    "пневмония": "J18.9",
    "отит": "H66.9",
    "цистит": "N30.9",
    "мигрень": "G43.9",
}


def _words(text: str) -> list[str]:
    return re.findall(r"[0-9a-zа-я]+", _plain(text))


def _padded(text: str) -> str:
    return " " + " ".join(_words(text)) + " "


def code_for(text: str) -> str | None:
    """The ICD-10 code of a diagnosis written in the text, most specific first.

    A Russian name of the table matches anywhere in the text, an alias only as whole
    words. Of several matches the longest name wins, then the longer code.
    """
    plain = _padded(text)
    found = [(code, name) for code, name in NAMES.items() if _padded(name) in plain]
    found += [(code, alias) for alias, code in ALIASES.items() if _padded(alias) in plain]
    return max(found, key=lambda item: (len(item[1]), len(item[0])))[0] if found else None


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

"""Names under which our 27 substances are sold and written in Kazakhstan (MED-31).

Doctors write the brand ("Нурофен 200 мг"), the Russian generic name ("ибупрофен"), or
less often the Latin one ("Ibuprofen"). Each name here maps to one active ingredient. A
name that maps to none of them is kept as written and shown as not recognised (FR-20).

The list covers single-ingredient products registered in Kazakhstan. Combination products
("Нурофен Плюс" with codeine, "Ко-Диротон" with a diuretic) are left out on purpose: they
would map to only one of their substances, so the safety check could miss the other one.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models as m

# ingredient: (Russian generic name, brands)
NAMES: dict[str, tuple[str, list[str]]] = {
    "warfarin": ("варфарин", ["Варфарин Никомед", "Варфарекс", "Мареван"]),
    "apixaban": ("апиксабан", ["Эликвис"]),
    "rivaroxaban": ("ривароксабан", ["Ксарелто"]),
    "ibuprofen": ("ибупрофен", ["Нурофен", "Ибуфен", "Бруфен", "Адвил", "Фаспик"]),
    "naproxen": ("напроксен", ["Налгезин", "Апранакс", "Тералив"]),
    "diclofenac": ("диклофенак", ["Вольтарен", "Ортофен", "Наклофен", "Диклоберл", "Олфен"]),
    "lisinopril": ("лизиноприл", ["Диротон", "Лизорил", "Даприл", "Синоприл"]),
    "enalapril": ("эналаприл", ["Энап", "Ренитек", "Берлиприл", "Эднит"]),
    "losartan": ("лозартан", ["Лозап", "Лориста", "Козаар", "Презартан"]),
    "valsartan": ("валсартан", ["Валсакор", "Диован", "Валз"]),
    "spironolactone": ("спиронолактон", ["Верошпирон", "Альдактон"]),
    "amoxicillin": ("амоксициллин", ["Флемоксин", "Амосин", "Оспамокс", "Хиконцил"]),
    "cefuroxime": ("цефуроксим", ["Зиннат", "Зинацеф", "Аксетин"]),
    "azithromycin": ("азитромицин", ["Сумамед", "Азитрал", "Хемомицин", "Зитролид"]),
    "clarithromycin": ("кларитромицин", ["Клацид", "Фромилид", "Клабакс", "Клеримед"]),
    "ciprofloxacin": ("ципрофлоксацин", ["Цифран", "Ципролет", "Ципробай", "Ципринол"]),
    "levofloxacin": ("левофлоксацин", ["Таваник", "Лефокцин", "Глево", "Флорацид"]),
    "atorvastatin": ("аторвастатин", ["Липримар", "Аторис", "Торвакард", "Тулип"]),
    "simvastatin": ("симвастатин", ["Зокор", "Вазилип", "Симгал", "Симвакард"]),
    "omeprazole": ("омепразол", ["Омез", "Ультоп", "Лосек", "Гастрозол"]),
    "paracetamol": ("парацетамол", ["Панадол", "Эффералган", "Калпол"]),
    "cetirizine": ("цетиризин", ["Зиртек", "Зодак", "Цетрин", "Парлазин"]),
    "metformin": ("метформин", ["Глюкофаж", "Сиофор", "Багомет", "Форметин"]),
    "levothyroxine": ("левотироксин", ["Эутирокс", "L-Тироксин", "Баготирокс"]),
    "carbamazepine": ("карбамазепин", ["Финлепсин", "Тегретол", "Зептол"]),
    "sertraline": ("сертралин", ["Золофт", "Асентра", "Стимулотон", "Серлифт"]),
    "salbutamol": ("сальбутамол", ["Вентолин", "Саламол Эко"]),
}

# The US name, when the Latin name differs from ours, so "Acetaminophen" maps too.
LATIN_SYNONYMS = {"acetaminophen": "paracetamol", "albuterol": "salbutamol"}


def all_names() -> list[tuple[str, str, bool]]:
    """(name, ingredient, is_brand) for every name we know, Latin ones included."""
    rows = []
    for ingredient, (generic, brands) in NAMES.items():
        rows.append((ingredient, ingredient, False))
        rows.append((generic, ingredient, False))
        rows += [(brand, ingredient, True) for brand in brands]
    rows += [(name, ingredient, False) for name, ingredient in LATIN_SYNONYMS.items()]
    return rows


def sync_names(session: Session) -> int:
    """Add the names that the database does not have yet; returns how many were added.

    Names are compared without case, so an existing "Варфарин" is not added again as
    "варфарин". Nothing is removed: a name typed earlier stays valid. The caller commits.
    """
    drug_ids = {d.ingredient: d.id for d in session.scalars(select(m.Drug))}
    known = {name.casefold() for name in session.scalars(select(m.DrugName.name))}
    added = 0
    for name, ingredient, is_brand in all_names():
        if ingredient not in drug_ids or name.casefold() in known:
            continue
        session.add(m.DrugName(drug_id=drug_ids[ingredient], name=name, is_brand=is_brand))
        known.add(name.casefold())
        added += 1
    session.flush()
    return added

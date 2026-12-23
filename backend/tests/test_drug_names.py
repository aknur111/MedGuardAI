"""Drug name normalisation (MED-31, FR-19, FR-20).

The test set is written as doctors write medicines in visit notes: brands and Russian
generic names in different cases and endings, with doses and forms, and Latin names. It
is kept by hand, separately from the name table, so that a missing or wrong entry in the
table shows up as a miss. The second list holds medicines outside our 27 substances; they
must stay unrecognised, never be mapped to a substance they are not.
"""

from __future__ import annotations

import pytest
from sqlalchemy import func, select
from test_extraction import answering, entity

from app import drug_names as dn
from app import extraction as ex
from app import models as m

WRITTEN = [
    ("Варфарин 5 мг", "warfarin"),
    ("варфарина", "warfarin"),
    ("Варфарекс", "warfarin"),
    ("Эликвис 5 мг 2 раза", "apixaban"),
    ("апиксабан", "apixaban"),
    ("Ксарелто 20", "rivaroxaban"),
    ("ривароксабана", "rivaroxaban"),
    ("Нурофен", "ibuprofen"),
    ("нурофена", "ibuprofen"),
    ("Нурофен Экспресс", "ibuprofen"),
    ("ибупрофен 400 мг", "ibuprofen"),
    ("Ибупрофена", "ibuprofen"),
    ("Ибуфен суспензия", "ibuprofen"),
    ("Ibuprofen", "ibuprofen"),
    ("Налгезин форте", "naproxen"),
    ("напроксен 500", "naproxen"),
    ("Апранакс", "naproxen"),
    ("Вольтарен", "diclofenac"),
    ("диклофенак в/м", "diclofenac"),
    ("Диклофенака натрия", "diclofenac"),
    ("Ортофен", "diclofenac"),
    ("Олфен", "diclofenac"),
    ("Диротон 10 мг", "lisinopril"),
    ("лизиноприл", "lisinopril"),
    ("Лизиноприла", "lisinopril"),
    ("Lisinopril 10 mg", "lisinopril"),
    ("Энап 10", "enalapril"),
    ("эналаприл", "enalapril"),
    ("Эналаприла малеат", "enalapril"),
    ("Ренитек", "enalapril"),
    ("Берлиприл 5", "enalapril"),
    ("Лозап 50 мг", "losartan"),
    ("лозартан", "losartan"),
    ("Лориста", "losartan"),
    ("Козаар", "losartan"),
    ("Валсакор 80", "valsartan"),
    ("валсартан", "valsartan"),
    ("Диован", "valsartan"),
    ("Верошпирон 25", "spironolactone"),
    ("спиронолактона", "spironolactone"),
    ("Флемоксин Солютаб 500", "amoxicillin"),
    ("Флемоксина", "amoxicillin"),
    ("амоксициллин 500 мг 3 раза", "amoxicillin"),
    ("Амоксициллина", "amoxicillin"),
    ("Amoxicillin", "amoxicillin"),
    ("Оспамокс", "amoxicillin"),
    ("Зиннат 250", "cefuroxime"),
    ("цефуроксим", "cefuroxime"),
    ("Цефуроксима аксетил", "cefuroxime"),
    ("Сумамед 500", "azithromycin"),
    ("сумамеда", "azithromycin"),
    ("азитромицин", "azithromycin"),
    ("Азитромицина", "azithromycin"),
    ("Хемомицин", "azithromycin"),
    ("Клацид", "clarithromycin"),
    ("кларитромицин 500", "clarithromycin"),
    ("Фромилид", "clarithromycin"),
    ("Цифран 500", "ciprofloxacin"),
    ("ципрофлоксацин", "ciprofloxacin"),
    ("Ципролет", "ciprofloxacin"),
    ("Ципробай", "ciprofloxacin"),
    ("Таваник", "levofloxacin"),
    ("левофлоксацин 500", "levofloxacin"),
    ("Левофлоксацина", "levofloxacin"),
    ("Липримар 20", "atorvastatin"),
    ("аторвастатин 20 мг на ночь", "atorvastatin"),
    ("Аторис", "atorvastatin"),
    ("Торвакард", "atorvastatin"),
    ("Аторвастатина", "atorvastatin"),
    ("Зокор", "simvastatin"),
    ("симвастатин", "simvastatin"),
    ("Вазилип", "simvastatin"),
    ("Омез 20 мг", "omeprazole"),
    ("омепразол", "omeprazole"),
    ("Омепразола", "omeprazole"),
    ("Ультоп", "omeprazole"),
    ("Лосек МАПС", "omeprazole"),
    ("Панадол", "paracetamol"),
    ("парацетамол 500 мг", "paracetamol"),
    ("Парацетамола", "paracetamol"),
    ("Эффералган", "paracetamol"),
    ("Acetaminophen", "paracetamol"),
    ("Калпол", "paracetamol"),
    ("Зиртек", "cetirizine"),
    ("цетиризин", "cetirizine"),
    ("Зодак", "cetirizine"),
    ("Цетрин", "cetirizine"),
    ("Глюкофаж 850", "metformin"),
    ("метформин 1000 мг", "metformin"),
    ("Метформина", "metformin"),
    ("Сиофор", "metformin"),
    ("Глюкофаж Лонг", "metformin"),
    ("Эутирокс 50 мкг", "levothyroxine"),
    ("левотироксин", "levothyroxine"),
    ("L-тироксин 100", "levothyroxine"),
    ("Финлепсин ретард", "carbamazepine"),
    ("карбамазепин", "carbamazepine"),
    ("Тегретол", "carbamazepine"),
    ("Золофт 50", "sertraline"),
    ("сертралин", "sertraline"),
    ("Асентра", "sertraline"),
    ("Стимулотон", "sertraline"),
    ("Вентолин", "salbutamol"),
    ("сальбутамол ингаляции", "salbutamol"),
    ("Сальбутамола", "salbutamol"),
    ("Саламол Эко", "salbutamol"),
    ("Albuterol", "salbutamol"),
]

NOT_OURS = [
    "Но-шпа",
    "Найз",
    "Кагоцел",
    "Арбидол",
    "Мезим форте",
    "Анальгин",
    "Аспирин",
    "Кардиомагнил",
    "Лоратадин",
    "Супрастин",
    "Амлодипин",
    "Бисопролол",
    "Метопролол",
    "Фуросемид",
    "Пантопразол",
    "Цефтриаксон",
    "Нимесулид",
    "Кетанов",
    "Мукалтин",
    "Витамин D",
    # Start like one of our names but are other medicines.
    "Тералиджен",
    "Аторика",
]

# Combination products: each holds more than one substance, so mapping it to one of them
# would hide the other from the safety check. They stay unrecognised.
COMBINATIONS = [
    "Ко-Диротон",
    "Нурофен Плюс",
    "Лозап плюс",
    "Энап-Н",
    "ибупрофен + парацетамол",
    "ибупрофен, парацетамол",
    "Ко-Ренитек 20 мг",
]


def known_names() -> dict[str, str]:
    return {ex.normalise(name): ingredient for name, ingredient, _ in dn.all_names()}


def match(text: str) -> str | None:
    return ex.match_drug(text, known_names())


def test_at_least_95_percent_of_written_medicines_map_to_the_right_substance():
    wrong = [(text, match(text), expected) for text, expected in WRITTEN if match(text) != expected]

    share = 1 - len(wrong) / len(WRITTEN)
    assert share >= 0.95, wrong


def test_medicines_outside_our_substances_stay_unrecognised():
    assert {text: match(text) for text in NOT_OURS} == dict.fromkeys(NOT_OURS)


def test_combination_products_stay_unrecognised():
    assert {text: match(text) for text in COMBINATIONS} == dict.fromkeys(COMBINATIONS)


def test_case_endings_still_match_but_other_words_do_not():
    assert match("Аториса") == "atorvastatin"
    assert match("Тераливом") == "naproxen"
    assert match("Аторика 60 мг") is None
    assert match("Тералиджен 5 мг") is None


def test_every_name_maps_to_its_own_substance():
    clashes = [
        (name, ingredient, match(name))
        for name, ingredient, _ in dn.all_names()
        if match(name) != ingredient
    ]
    assert clashes == []


def test_every_substance_has_a_russian_generic_name_and_a_brand():
    for ingredient, (generic, brands) in dn.NAMES.items():
        assert generic and generic == generic.lower(), ingredient
        assert brands, ingredient


# ---------------------------------------------------------------- in the database


def test_sync_adds_missing_names_once_and_ignores_case(world):
    with world.session() as session:
        session.add(m.DrugName(drug_id=world.drug_ids["warfarin"], name="Варфарин"))
        session.commit()

        added = dn.sync_names(session)
        session.commit()

        assert added > 0
        assert dn.sync_names(session) == 0
        names = session.scalars(
            select(m.DrugName.name).where(m.DrugName.drug_id == world.drug_ids["warfarin"])
        ).all()
        assert sorted(name.casefold() for name in names).count("варфарин") == 1
        assert {"Мареван", "warfarin"} <= set(names)
        total = session.scalar(select(func.count()).select_from(m.DrugName))
        assert total == len({n.casefold() for n, i, _ in dn.all_names() if i in world.drug_ids})


@pytest.mark.parametrize(
    ("written", "ingredient"),
    [("Ибупрофен 400 мг 3 раза в день", "ibuprofen"), ("Аторис 20 мг", "atorvastatin")],
)
def test_extracted_medicine_is_mapped_through_the_api(world, written, ingredient):
    from app.api.extraction import get_chat

    with world.session() as session:
        dn.sync_names(session)
        session.commit()
    note = f"Жалоб нет. Принимает {written}."
    visit = world.client.post(
        f"/patients/{world.patient_ids['a']}/visits",
        headers=world.headers("doctor_a"),
        json={"note": note},
    ).json()
    chat = answering({"entities": [entity("medication", written)]})
    world.client.app.dependency_overrides[get_chat] = lambda: chat

    response = world.client.post(
        f"/visits/{visit['id']}/extract", headers=world.headers("doctor_a")
    )

    suggestion = response.json()["suggestions"][0]
    assert suggestion["drug_id"] == world.drug_ids[ingredient]
    assert suggestion["mapped"] is True


def test_an_unknown_medicine_is_kept_and_shown_as_not_recognised(world):
    from app.api.extraction import get_chat

    with world.session() as session:
        dn.sync_names(session)
        session.commit()
    visit = world.client.post(
        f"/patients/{world.patient_ids['a']}/visits",
        headers=world.headers("doctor_a"),
        json={"note": "Принимает Найз 100 мг."},
    ).json()
    chat = answering({"entities": [entity("medication", "Найз 100 мг")]})
    world.client.app.dependency_overrides[get_chat] = lambda: chat

    response = world.client.post(
        f"/visits/{visit['id']}/extract", headers=world.headers("doctor_a")
    )

    suggestion = response.json()["suggestions"][0]
    assert suggestion["text"] == "Найз 100 мг"
    assert suggestion["drug_id"] is None
    assert suggestion["mapped"] is False

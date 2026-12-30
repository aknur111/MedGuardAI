"""Medicine search for the prescription screen (FR-20, MED-36)."""

import time

import pytest

from app import drug_names as dn


@pytest.fixture
def searchable(world):
    with world.session() as session:
        dn.sync_names(session)
        session.commit()
    return world


def search(world, q, limit=10):
    response = world.client.get(
        "/drugs", params={"q": q, "limit": limit}, headers=world.headers("doctor_a")
    )
    assert response.status_code == 200, response.text
    return response.json()


def ingredients(items):
    return [item["ingredient"] for item in items]


def test_a_brand_finds_its_substance_and_says_which_name_matched(searchable):
    first = search(searchable, "нурофен")[0]
    assert first["ingredient"] == "ibuprofen"
    assert first["name"] == "ибупрофен"
    assert first["matched"] == "Нурофен"
    assert "Нурофен" in first["brands"]
    assert first["drug_class"]


def test_russian_generic_latin_and_us_names(searchable):
    assert ingredients(search(searchable, "Амоксициллин"))[0] == "amoxicillin"
    assert ingredients(search(searchable, "ibuprofen"))[0] == "ibuprofen"
    assert ingredients(search(searchable, "acetaminophen"))[0] == "paracetamol"


def test_the_beginning_of_a_name_is_enough_and_case_and_yo_do_not_matter(searchable):
    assert ingredients(search(searchable, "АМОКС"))[0] == "amoxicillin"
    assert "levothyroxine" in ingredients(search(searchable, "l-тирокс"))
    assert ingredients(search(searchable, "вероШПИРОН"))[0] == "spironolactone"


def test_every_word_must_start_a_word_of_the_name(searchable):
    assert ingredients(search(searchable, "варфарин никомед")) == ["warfarin"]
    assert search(searchable, "варфарин эналаприл") == []


def test_an_unknown_medicine_finds_nothing(searchable):
    assert search(searchable, "но-шпа") == []


def test_an_empty_query_lists_drugs_by_name_up_to_the_limit(searchable):
    items = search(searchable, "", limit=5)
    assert len(items) == 5
    assert [i["name"] for i in items] == sorted(i["name"] for i in items)


def test_the_intended_drug_is_in_the_top_three_for_at_least_90_percent_of_50_queries(
    searchable,
):
    # FR-20 acceptance: brands and generic names as a doctor starts typing them.
    queries = []
    for ingredient, (generic, brands) in dn.NAMES.items():
        queries.append((generic[: max(4, len(generic) // 2)], ingredient))
        queries.append((brands[0][:5], ingredient))
    queries = queries[:50]
    assert len(queries) == 50

    hits = sum(ingredient in ingredients(search(searchable, q)[:3]) for q, ingredient in queries)
    assert hits / len(queries) >= 0.9, hits


def test_search_answers_in_under_a_second(searchable):
    started = time.perf_counter()
    search(searchable, "кла")
    assert time.perf_counter() - started < 1.0


def test_only_doctors_may_search(searchable):
    client = searchable.client
    assert client.get("/drugs?q=нурофен").status_code == 401
    for login in ("patient_a", "admin"):
        assert client.get("/drugs?q=нурофен", headers=searchable.headers(login)).status_code == 403

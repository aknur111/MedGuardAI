import re

import catalog
import pytest
from engine_support import KNOWLEDGE

from app import icd10


def test_every_condition_of_the_synthetic_data_has_a_valid_code_with_a_name():
    for code, (title, _, _) in catalog.CONDITIONS.items():
        assert re.match(icd10.CODE_PATTERN, code)
        assert icd10.NAMES[code] == title


def test_every_diagnosis_named_by_a_rule_can_be_found():
    for rule in KNOWLEDGE.rules:
        if rule.condition_code:
            assert icd10.name_of(rule.condition_code), rule.condition_code


@pytest.mark.parametrize(
    ("query", "code"),
    [
        ("I10", "I10"),
        ("k29", "K29.5"),
        ("гастрит", "K29.5"),
        ("АСТМА", "J45.9"),
        ("печеночная", "K72"),
        ("отек", "T78.3"),
    ],
)
def test_a_diagnosis_is_found_by_code_or_name(query, code):
    assert code in [found for found, _ in icd10.search(query)]


@pytest.mark.parametrize("query", ["", "   ", "zzz", "9.5", "[", ".*"])
def test_nothing_is_found_for_text_that_matches_no_diagnosis(query):
    assert icd10.search(query) == []


def test_a_subcode_is_named_after_its_category():
    assert icd10.name_of("K25.4") == "Язва желудка"
    assert icd10.name_of("Z99") is None and icd10.name_of(None) is None


def test_the_search_is_available_to_a_signed_in_doctor(world):
    response = world.client.get(
        "/icd10", params={"query": "гипертензия"}, headers=world.headers("doctor_a")
    )

    assert response.json() == [{"code": "I10", "name": "Артериальная гипертензия"}]
    short = world.client.get("/icd10", params={"query": "a"}, headers=world.headers("doctor_a"))
    assert short.status_code == 422

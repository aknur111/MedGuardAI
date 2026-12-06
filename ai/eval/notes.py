"""Invented, annotated visit notes for evaluating the extraction (MED-34, Section 9.3).

The notes are generated from the same catalogue as the synthetic patients, from a fixed
seed, so the set is reproducible and contains no real data (NFR-21). Each note carries
the gold entities: what a correct extraction must find. Negated mentions ("аллергии
отрицает", "от ибупрофена отказался") are written into the notes on purpose and are not
gold entities, because a suggestion for them would be wrong.

The first DEV_SIZE notes may be looked at while improving prompts; the rest are the
held-out test set on which FR-17 (F1 >= 0.80 for medicines and allergies) is measured.
"""

from __future__ import annotations

import random
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "data"))

import catalog

DEV_SIZE = 20
DEFAULT_SIZE = 100
DEFAULT_SEED = 2026

# Russian generic names (МНН) as doctors write them.
RU_GENERIC = {
    "warfarin": "варфарин",
    "apixaban": "апиксабан",
    "rivaroxaban": "ривароксабан",
    "ibuprofen": "ибупрофен",
    "naproxen": "напроксен",
    "diclofenac": "диклофенак",
    "lisinopril": "лизиноприл",
    "enalapril": "эналаприл",
    "losartan": "лозартан",
    "valsartan": "валсартан",
    "spironolactone": "спиронолактон",
    "amoxicillin": "амоксициллин",
    "cefuroxime": "цефуроксим",
    "azithromycin": "азитромицин",
    "clarithromycin": "кларитромицин",
    "ciprofloxacin": "ципрофлоксацин",
    "levofloxacin": "левофлоксацин",
    "atorvastatin": "аторвастатин",
    "simvastatin": "симвастатин",
    "omeprazole": "омепразол",
    "paracetamol": "парацетамол",
    "cetirizine": "цетиризин",
    "metformin": "метформин",
    "levothyroxine": "левотироксин",
    "carbamazepine": "карбамазепин",
    "sertraline": "сертралин",
    "salbutamol": "сальбутамол",
}

# How doctors shorten diagnoses in notes; the full title is used otherwise.
CONDITION_SHORT = {
    "I10": ["АГ", "Гипертоническая болезнь", "Артериальная гипертензия"],
    "E11.9": ["СД 2 типа", "Сахарный диабет 2 типа"],
    "I48.9": ["ФП", "Фибрилляция предсердий"],
    "I50.9": ["ХСН", "Сердечная недостаточность"],
    "K29.5": ["Хр. гастрит", "Хронический гастрит"],
    "J45.9": ["БА", "Бронхиальная астма"],
}

DOSES = {
    "warfarin": "5 мг",
    "apixaban": "5 мг",
    "rivaroxaban": "20 мг",
    "ibuprofen": "400 мг",
    "naproxen": "500 мг",
    "diclofenac": "50 мг",
    "lisinopril": "10 мг",
    "enalapril": "10 мг",
    "losartan": "50 мг",
    "valsartan": "80 мг",
    "spironolactone": "25 мг",
    "amoxicillin": "500 мг",
    "cefuroxime": "500 мг",
    "azithromycin": "500 мг",
    "clarithromycin": "500 мг",
    "ciprofloxacin": "500 мг",
    "levofloxacin": "500 мг",
    "atorvastatin": "20 мг",
    "simvastatin": "20 мг",
    "omeprazole": "20 мг",
    "paracetamol": "500 мг",
    "cetirizine": "10 мг",
    "metformin": "1000 мг",
    "levothyroxine": "75 мкг",
    "carbamazepine": "200 мг",
    "sertraline": "50 мг",
    "salbutamol": "2 вдоха",
}
FREQUENCIES = [
    "1 р/д",
    "2 р/д",
    "3 раза в день",
    "утром",
    "на ночь",
    "по требованию",
    "2 раза в день",
    "1 раз в день",
]
ALLERGY_GROUPS = {
    "penicillin": ["пенициллины", "пенициллин"],
    "cephalosporin": ["цефалоспорины"],
    "macrolide": ["макролиды"],
    "nsaid": ["НПВС"],
}
REACTIONS = ["крапивница", "сыпь", "отёк Квинке", "зуд", "одышка"]
COMPLAINTS = [
    "Жалобы на головную боль 3 дня.",
    "Жалобы на кашель и заложенность носа.",
    "Беспокоит изжога после еды.",
    "Жалобы на боль в коленях при ходьбе.",
    "Жалобы на слабость, плохой сон.",
    "Жалобы на сердцебиение при нагрузке.",
]
OBSERVATIONS = ["АД {}/{}", "ЧСС {}", "t 37,{}", "SpO2 9{}%"]


@dataclass(frozen=True)
class Gold:
    kind: str  # condition, allergy, medication, observation
    value: str  # ingredient, drug class, ICD-10 code or the observation text
    surface: str  # how it is written in the note


@dataclass
class Note:
    id: str
    text: str
    gold: list[Gold] = field(default_factory=list)
    negated: list[str] = field(default_factory=list)


def _drug_surface(rng: random.Random, ingredient: str) -> str:
    brands = catalog.DRUGS[ingredient][1]
    if brands and rng.random() < 0.5:
        return rng.choice(brands)
    generic = RU_GENERIC[ingredient]
    return generic.capitalize() if rng.random() < 0.5 else generic


def _observation(rng: random.Random) -> str:
    template = rng.choice(OBSERVATIONS)
    if template.startswith("АД"):
        return template.format(rng.randint(110, 165), rng.randint(65, 100))
    if template.startswith("ЧСС"):
        return template.format(rng.randint(58, 104))
    return template.format(rng.randint(0, 9))


def make_note(rng: random.Random, number: int) -> Note:
    note = Note(id=f"N{number:03d}", text="")
    parts = [rng.choice(COMPLAINTS)]

    codes = rng.sample(sorted(catalog.CONDITIONS), k=rng.randint(1, 2))
    taken: list[str] = []
    for code in codes:
        title, usual, _ = catalog.CONDITIONS[code]
        surface = rng.choice(CONDITION_SHORT.get(code, [title]))
        parts.append(f"{surface}.")
        note.gold.append(Gold("condition", code, surface))
        taken.append(rng.choice(usual))
    if rng.random() < 0.6:
        taken.append(rng.choice(catalog.OVER_THE_COUNTER))
    for ingredient in dict.fromkeys(taken):
        surface = _drug_surface(rng, ingredient)
        dose = DOSES[ingredient] if rng.random() < 0.7 else ""
        otc = ingredient in catalog.OVER_THE_COUNTER
        choices = (
            FREQUENCIES if otc else [f for f in FREQUENCIES if f != "по требованию"]
        )
        frequency = rng.choice(choices) if rng.random() < 0.8 else ""
        lead = rng.choice(
            ["Сам пьёт", "Принимает", ""] if otc else ["Принимает", "Получает", ""]
        )
        if not lead:  # the name starts the sentence
            surface = surface[0].upper() + surface[1:]
        text = " ".join(x for x in [lead, surface, dose, frequency] if x)
        parts.append(text + ".")
        note.gold.append(Gold("medication", ingredient, surface))

    if rng.random() < 0.35:
        group, words = rng.choice(sorted(ALLERGY_GROUPS.items()))
        surface = rng.choice(words)
        parts.append(f"Аллергия на {surface} ({rng.choice(REACTIONS)}).")
        note.gold.append(Gold("allergy", group, surface))
    elif rng.random() < 0.2:
        ingredient = rng.choice(sorted(set(catalog.DRUGS) - set(taken)))
        surface = RU_GENERIC[ingredient]
        parts.append(f"На {surface} {rng.choice(REACTIONS)}.")
        note.gold.append(Gold("allergy", ingredient, surface))
    else:
        phrase = rng.choice(
            [
                "Аллергии отрицает.",
                "Аллергия на лекарства: нет.",
                "Лекарственной аллергии не отмечает.",
            ]
        )
        parts.append(phrase)
        note.negated.append(phrase)

    if rng.random() < 0.3:  # a stopped medicine: must not be suggested
        stopped = rng.choice(sorted(set(catalog.OVER_THE_COUNTER) - set(taken)))
        phrase = f"{RU_GENERIC[stopped].capitalize()} больше не принимает."
        parts.append(phrase)
        note.negated.append(phrase)

    observations = {_observation(rng) for _ in range(rng.randint(1, 2))}
    for observation in sorted(observations):
        parts.append(f"{observation}.")
        note.gold.append(Gold("observation", observation, observation))

    body = parts[:1] + rng.sample(parts[1:-1], k=len(parts) - 2) + parts[-1:]
    note.text = " ".join(body)
    return note


def make_notes(size: int = DEFAULT_SIZE, seed: int = DEFAULT_SEED) -> list[Note]:
    rng = random.Random(seed)
    return [make_note(rng, number) for number in range(1, size + 1)]


def split(notes: list[Note]) -> tuple[list[Note], list[Note]]:
    return notes[:DEV_SIZE], notes[DEV_SIZE:]

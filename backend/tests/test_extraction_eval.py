"""MED-34: the annotated notes and the entity-level scorer, with fake models."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ai.eval import extraction as evaluation  # noqa: E402
from ai.eval.notes import DEV_SIZE, make_notes, split  # noqa: E402


def perfect_model(notes):
    """Answers each note with its gold entities and the negated mentions marked."""
    by_text = {n.text: n for n in notes}

    def chat(system, prompt, schema):
        note = next(n for text, n in by_text.items() if text in prompt)
        items = [
            {"kind": g.kind, "text": g.surface, "dose": None, "frequency": None, "negated": False}
            for g in note.gold
        ] + [
            {
                "kind": "allergy",
                "text": phrase.rstrip("."),
                "dose": None,
                "frequency": None,
                "negated": True,
            }
            for phrase in note.negated
        ]
        return json.dumps({"entities": items}, ensure_ascii=False)

    return chat


def test_the_notes_are_reproducible_and_split():
    first, again, other = make_notes(30, 7), make_notes(30, 7), make_notes(30, 8)

    assert [n.text for n in first] == [n.text for n in again]
    assert [n.text for n in first] != [n.text for n in other]
    dev, test = split(make_notes())
    assert len(dev) == DEV_SIZE and len(test) == 80


def test_every_gold_entity_is_written_in_its_note():
    for note in make_notes():
        for gold in note.gold:
            assert gold.surface in note.text, (note.id, gold)
        assert {g.kind for g in note.gold} >= {"condition", "medication", "observation"}


def test_a_perfect_model_scores_one():
    notes = make_notes(40)

    score = evaluation.evaluate(notes, perfect_model(notes), "perfect", log=lambda _: None)

    for kind in evaluation.KINDS:
        counts = score.counts[kind]
        assert counts.fp == counts.fn == 0, kind
    assert score.counts["medication"].f1 == 1.0 and score.valid_share == 1.0
    meta = {
        "date": "d",
        "model": "perfect",
        "split": "test",
        "seed": 1,
        "size": 40,
        "machine": "test",
    }
    assert "**met**" in evaluation.report(score, meta)


def test_suggesting_a_negated_mention_or_missing_one_costs_points():
    notes = [n for n in make_notes(60) if n.negated][:5]

    def careless(system, prompt, schema):
        note = next(n for n in notes if n.text in prompt)
        items = [
            {"kind": g.kind, "text": g.surface, "dose": None, "frequency": None, "negated": False}
            for g in note.gold
            if g.kind != "medication"  # misses every medicine
        ] + [
            {
                "kind": "allergy",
                "text": phrase.rstrip("."),
                "dose": None,
                "frequency": None,
                "negated": False,
            }  # treats "аллергии отрицает" as an allergy
            for phrase in note.negated
        ]
        return json.dumps({"entities": items}, ensure_ascii=False)

    score = evaluation.evaluate(notes, careless, "careless", log=lambda _: None)

    assert score.counts["medication"].recall == 0.0
    assert score.counts["allergy"].fp + score.counts["medication"].fp >= len(notes)
    meta = {
        "date": "d",
        "model": "careless",
        "split": "test",
        "seed": 1,
        "size": 5,
        "machine": "test",
    }
    assert "**not met**" in evaluation.report(score, meta)


def test_matching_accepts_endings_and_doses_but_not_other_drugs():
    assert evaluation.same_thing("Нурофена 400 мг 3 р/д", "Нурофен")
    assert evaluation.same_thing("сахарный диабет 2 типа", "СД 2 типа") is False
    assert evaluation.same_thing("варфарин", "Варфарин")
    assert evaluation.same_thing("лозартан", "лизиноприл") is False

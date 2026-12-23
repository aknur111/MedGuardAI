"""Entity-level evaluation of the extraction (MED-34, FR-17, Section 9.4).

    python -m ai.eval.extraction --model qwen3.5:4b            # held-out test notes
    python -m ai.eval.extraction --split dev --limit 5         # quick look while tuning

A predicted entity counts as correct when it has the right kind and names the same
thing as a gold entity of the note (same words, any Russian ending), each gold entity
matched at most once. Negated mentions are not gold, so suggesting them is a false
positive. The report gives precision, recall and F1 per kind, the share of answers that
validate against the schema, and latency; FR-17 asks F1 >= 0.80 for medicines and
allergies.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app import extraction as ex

from ai.eval.notes import DEFAULT_SEED, DEFAULT_SIZE, Gold, Note, make_notes, split

KINDS = ("medication", "allergy", "condition", "observation")
TARGET_F1 = 0.80  # FR-17, medicines and allergies


def same_thing(predicted: str, gold: str) -> bool:
    """The prediction names the gold entity: all gold words occur in it (any Russian
    ending), and it is not a long stretch of text that happens to contain them."""
    extra = len(ex._words(predicted)) - len(ex._words(gold))
    return ex.occurs_in(gold, predicted) and extra <= 7


@dataclass
class Counts:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else math.nan

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else math.nan

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        if math.isnan(p) or math.isnan(r) or p + r == 0:
            return 0.0 if self.tp + self.fp + self.fn else math.nan
        return 2 * p * r / (p + r)


@dataclass
class NoteResult:
    note_id: str
    valid: bool
    error: str | None
    seconds: float
    predicted: list[tuple[str, str]]
    missed: list[tuple[str, str]]
    wrong: list[tuple[str, str]]


@dataclass
class Score:
    counts: dict[str, Counts] = field(
        default_factory=lambda: {k: Counts() for k in KINDS}
    )
    notes: list[NoteResult] = field(default_factory=list)

    @property
    def answered(self) -> list[NoteResult]:
        """Notes the model answered at all (not timed out or unreachable)."""
        return [
            n for n in self.notes if n.error is None or n.error.startswith("The model")
        ]

    @property
    def valid_share(self) -> float:
        answered = self.answered
        return sum(n.valid for n in answered) / len(answered) if answered else math.nan


def score_note(note: Note, result: ex.Extraction, score: Score) -> None:
    open_gold: list[Gold] = list(note.gold)
    wrong = []
    for entity in result.entities:
        match = next(
            (
                g
                for g in open_gold
                if g.kind == entity.kind and same_thing(entity.text, g.surface)
            ),
            None,
        )
        if match is None:
            score.counts[entity.kind].fp += 1
            wrong.append((entity.kind, entity.text))
        else:
            score.counts[entity.kind].tp += 1
            open_gold.remove(match)
    for gold in open_gold:
        score.counts[gold.kind].fn += 1
    score.notes.append(
        NoteResult(
            note_id=note.id,
            valid=result.error is None,
            error=result.error,
            seconds=result.seconds,
            predicted=[(e.kind, e.text) for e in result.entities],
            missed=[(g.kind, g.surface) for g in open_gold],
            wrong=wrong,
        )
    )


def evaluate(
    notes: list[Note], chat: ex.Chat, model: str, log=print, warm_up=True
) -> Score:
    """Scores every note. One unscored call first loads the model into memory, so the
    first note does not pay the cold start (measured separately in MED-28)."""
    score = Score()
    if warm_up and notes:
        ex.extract(notes[0].text, chat, model=model)
    for note in notes:
        result = ex.extract(note.text, chat, model=model)
        score_note(note, result, score)
        log(
            f"  {note.id}: {result.seconds:.1f} s, {len(result.entities)} entities"
            + ("" if result.error is None else f", error: {result.error}")
        )
    return score


def fmt(value: float, digits: int = 2) -> str:
    return "n/a" if math.isnan(value) else f"{value:.{digits}f}"


def report(score: Score, meta: dict) -> str:
    times = [n.seconds for n in score.notes]
    ordered = sorted(times)
    p95 = ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)] if ordered else math.nan
    lines = [
        "# Extraction evaluation (MED-34)",
        "",
        (
            f"{meta['date']}: model {meta['model']}, {len(score.notes)} {meta['split']} notes "
            f"(seed {meta['seed']}, {meta['size']} generated), {meta['machine']}."
        ),
        "",
        "| Kind | Precision | Recall | F1 | TP | FP | FN |",
        "|---|---|---|---|---|---|---|",
    ]
    for kind in KINDS:
        c = score.counts[kind]
        lines.append(
            f"| {kind} | {fmt(c.precision)} | {fmt(c.recall)} | {fmt(c.f1)} "
            f"| {c.tp} | {c.fp} | {c.fn} |"
        )
    target = [score.counts[k].f1 for k in ("medication", "allergy")]
    passed = all(not math.isnan(f) and f >= TARGET_F1 for f in target)
    lines += [
        "",
        (
            f"Valid JSON: {fmt(100 * score.valid_share, 0)} % of {len(score.answered)} answers"
            f" ({len(score.notes) - len(score.answered)} notes got no answer: timeout or model"
            " not reachable; their entities count as missed). "
            f"Latency per note: median {fmt(statistics.median(times) if times else math.nan, 1)}"
            f" s, p95 {fmt(p95, 1)} s."
        ),
        "",
        (
            f"FR-17 (F1 >= {TARGET_F1} for medicines and allergies, always valid JSON): "
            f"**{'met' if passed and score.valid_share == 1 else 'not met'}**."
        ),
        "",
        "## Errors",
        "",
        "| Note | Missed | Wrong |",
        "|---|---|---|",
    ]
    for n in score.notes:
        if n.missed or n.wrong:
            missed = "; ".join(f"{k}: {t}" for k, t in n.missed)
            wrong = "; ".join(f"{k}: {t}" for k, t in n.wrong)
            lines.append(f"| {n.note_id} | {missed} | {wrong} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate the extraction (MED-34)")
    parser.add_argument("--model", default=os.environ.get("LLM_MODEL", "qwen3.5:4b"))
    parser.add_argument(
        "--url", default=os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
    )
    parser.add_argument("--split", choices=["dev", "test"], default="test")
    parser.add_argument("--size", type=int, default=DEFAULT_SIZE)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument(
        "--limit", type=int, default=0, help="Evaluate only the first N notes"
    )
    parser.add_argument(
        "--machine", default="not stated", help="Hardware, for the report"
    )
    parser.add_argument("--out", default="docs/eval/extraction-report")
    args = parser.parse_args(argv)

    dev, test = split(make_notes(args.size, args.seed))
    notes = dev if args.split == "dev" else test
    if args.limit:
        notes = notes[: args.limit]
    chat = ex.ollama_chat(args.url, args.model)
    print(f"Evaluating {args.model} on {len(notes)} {args.split} notes ...")
    score = evaluate(notes, chat, args.model)
    meta = {
        "date": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "model": args.model,
        "split": args.split,
        "seed": args.seed,
        "size": args.size,
        "machine": args.machine,
    }
    text = report(score, meta)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".md").write_text(text, encoding="utf-8")
    raw = {
        "meta": meta,
        "counts": {k: vars(c) for k, c in score.counts.items()},
        "notes": [vars(n) for n in score.notes],
    }
    out.with_suffix(".json").write_text(json.dumps(raw, ensure_ascii=False, indent=2))
    print("\n" + text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

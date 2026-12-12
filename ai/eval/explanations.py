"""Evaluation of the alert explanations (MED-33, FR-32, Section 9.4).

    python -m ai.eval.explanations --judge qwen3:14b

Takes 100 interaction alerts of our 27 substances as the engine would raise them
(every DDInter "major" pair, every "minor" pair and a seeded sample of the "moderate"
ones, with the curated text where we have it), retrieves openFDA label passages the way
the API does (bge-m3, cosine distance, here in memory instead of pgvector), and runs the
explanation with its checks.

FR-32 asks that at most 5 % of the statements shown to the doctor are unsupported. Each
shown sentence is judged against the passage it cites by a second, larger model
(`--judge`); the sheet `explanations-review.md` lists every sentence with its passage so
that a team member can check the judge by hand.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "data"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

import httpx
from app import explanation as xp
from app import knowledge as kb
from app.extraction import ModelUnavailable, ollama_chat

from ai.eval.notes import RU_GENERIC

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = 100
SEED = 2026
TARGET = 0.05

JUDGE_SYSTEM = """You check a statement written for a doctor against a source passage.
The statement is in Russian, the passage in English or Russian. Answer "supported": true
only if everything the statement claims is said in the passage (paraphrase is fine);
false if it adds a fact, a number, a medicine or a degree of risk that the passage does
not give, or contradicts it. Answer only JSON."""

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {"supported": {"type": "boolean"}, "why": {"type": "string"}},
    "required": ["supported", "why"],
}


def alerts(pairs: dict, rng: random.Random) -> list[xp.AlertFacts]:
    """The interaction alerts of the sample, as the engine words them."""
    from app.engine import curated

    texts = {
        frozenset({r.ingredient, r.other_ingredient}): (r.mechanism, r.recommendation)
        for r in curated.RULES
        if r.kind.value == "interaction"
    }
    by_level: dict[str, list] = {"major": [], "moderate": [], "minor": []}
    for pair in sorted(pairs.values(), key=lambda p: p.code):
        by_level[pair.level].append(pair)
    room = SAMPLE - len(by_level["major"]) - len(by_level["minor"])
    chosen = by_level["major"] + rng.sample(by_level["moderate"], room) + by_level["minor"]
    facts = []
    for pair in chosen:
        level = kb.LEVELS[pair.level]
        mechanism, recommendation = texts.get(pair.ingredients, kb.GENERIC_TEXT[level])
        proposed, other = (
            (pair.drug_a, pair.drug_b)
            if rng.random() < 0.5
            else (
                pair.drug_b,
                pair.drug_a,
            )
        )
        facts.append(
            xp.AlertFacts(
                kind="interaction",
                level=level.value,
                proposed=proposed,
                conflicting=other,
                other=other,
                mechanism=mechanism,
                recommendation=recommendation,
                generic_rule=pair.ingredients not in texts,
            )
        )
    return facts


def label_passages(ingredients: list[str], log=print) -> list[xp.Passage]:
    from load_knowledge import newest_label

    passages = []
    with httpx.Client(timeout=60) as client:
        for ingredient in ingredients:
            label = newest_label(client, ingredient)
            if label is None:
                log(f"  no label for {ingredient}")
                continue
            for section in kb.label_sections(ingredient, label):
                for number, text in enumerate(kb.chunk(section.text)):
                    passages.append(
                        xp.Passage(
                            text=text,
                            id=len(passages) + 1,
                            ingredient=ingredient,
                            section=section.section,
                            source=f"{kb.LABEL_SOURCE} {section.source_version} #{number}",
                            url=section.url,
                        )
                    )
    return passages


def nearest(
    query: list[float], passages: list[xp.Passage], vectors: dict, ingredients: set[str]
) -> list[xp.Passage]:
    scored = [
        (1 - xp.cosine(query, vectors[p.id]), p) for p in passages if p.ingredient in ingredients
    ]
    scored.sort(key=lambda item: item[0])
    return [
        xp.Passage(**{**vars(p), "distance": distance}) for distance, p in scored[: xp.CANDIDATES]
    ]


def judge_source(alert: xp.AlertFacts, number: int, evidence: list[xp.Passage]) -> str:
    """What the judge sees: the cited text with where it comes from. The rule text is
    the engine's statement about exactly this pair, so naming the two medicines is
    supported by it."""
    if number == 0:
        return (
            f"MedGuard rule for the combination of {alert.proposed} and {alert.other}: "
            f"{alert.rule_text}"
        )
    passage = evidence[number - 1]
    return f"From the {passage.ingredient} drug label ({passage.section}): {passage.text}"


def rejudge(path: Path, judge_chat) -> dict:
    """Judge the shown sentences of an earlier run again, with `judge_source`."""
    data = json.loads(path.read_text())
    for record in data["records"]:
        alert = xp.AlertFacts(**record["alert"])
        evidence = [
            xp.Passage(text=e["text"], ingredient=e["ingredient"], section=e["section"])
            for e in record["evidence"]
        ]
        for shown in record["shown"]:
            shown["source"] = judge_source(alert, shown["passage"], evidence)
            shown["supported"], shown["why"] = judge(judge_chat, shown["text"], shown["source"])
    return data


def judge(chat, statement: str, passage: str) -> tuple[bool | None, str]:
    prompt = f"Passage:\n{passage}\n\nStatement:\n{statement}"
    try:
        answer = json.loads(chat(JUDGE_SYSTEM, prompt, JUDGE_SCHEMA))
        return bool(answer["supported"]), str(answer.get("why", ""))
    except (ModelUnavailable, ValueError, KeyError, TypeError) as error:
        return None, f"judge failed: {error}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate the alert explanations (MED-33)")
    parser.add_argument("--model", default=os.environ.get("LLM_MODEL", "qwen3.5:4b"))
    parser.add_argument("--embed-model", default=os.environ.get("EMBED_MODEL", "bge-m3"))
    parser.add_argument("--judge", default="qwen3:14b", help="Larger model that judges support")
    parser.add_argument("--url", default=os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434"))
    parser.add_argument("--ddinter-dir", type=Path, help="Downloaded DDInter CSV files")
    parser.add_argument("--seed", type=int, default=SEED, help="Sample of moderate pairs")
    parser.add_argument("--machine", default="not stated")
    parser.add_argument("--out", default="docs/eval/explanations")
    parser.add_argument("--rejudge", type=Path, help="Judge an earlier run's JSON again")
    args = parser.parse_args(argv)

    if args.rejudge:
        data = rejudge(args.rejudge, ollama_chat(args.url, args.judge, timeout=300))
        data["meta"]["judge"] = args.judge + " (judged again with the source named)"
        out = Path(args.out)
        out.with_suffix(".json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
        text = report(data["records"], data["meta"])
        out.with_suffix(".md").write_text(text, encoding="utf-8")
        write_review(out, review(data["records"]))
        print(text)
        return 0

    from load_knowledge import download_ddinter

    rng = random.Random(args.seed)
    ingredients = set(RU_GENERIC)
    with httpx.Client(timeout=120) as client:
        pairs = kb.select_pairs(download_ddinter(client, args.ddinter_dir), ingredients)
    sample = alerts(pairs, rng)
    print(f"{len(sample)} alerts; fetching labels ...")
    passages = label_passages(sorted(ingredients))
    embed = xp.ollama_embed(args.url, args.embed_model, timeout=600)
    vectors = {}
    for start in range(0, len(passages), 32):
        batch = passages[start : start + 32]
        for passage, vector in zip(batch, embed([p.text for p in batch]), strict=True):
            vectors[passage.id] = vector
    print(f"{len(passages)} passages embedded")

    # The same names as the API's filter (app.api.explanations.medicine_names).
    names = {**{i: i for i in ingredients}, **{ru: i for i, ru in xp.RUSSIAN_NAMES.items()}}
    from catalog import DRUGS

    for ingredient, (_, brands) in DRUGS.items():
        names.update({brand.lower(): ingredient for brand in brands})
    chat = ollama_chat(args.url, args.model)
    judge_chat = ollama_chat(args.url, args.judge, timeout=300)
    similarity = xp.similarity_from(embed)

    # Load the writing model once before timing, as a running server would have it.
    ollama_chat(args.url, args.model, timeout=600)(xp.SYSTEM, "Ответь JSON.", xp.SCHEMA)
    records, results = [], []
    for number, alert in enumerate(sample, 1):
        query = embed([xp.query_text(alert)])[0]
        found = nearest(query, passages, vectors, {alert.proposed, alert.other})
        started = time.perf_counter()
        result = xp.explain(
            alert, found, chat, model=args.model, names=names, similarity=similarity
        )
        seconds = time.perf_counter() - started
        results.append(result)
        records.append(
            {
                "n": number,
                "alert": vars(alert),
                "mode": result.mode,
                "reason": result.reason,
                "text": result.text,
                "seconds": round(seconds, 2),
                "evidence": [
                    {
                        "ingredient": p.ingredient,
                        "section": p.section,
                        "distance": round(p.distance, 3),
                        "text": p.text,
                    }
                    for p in result.evidence
                ],
                "dropped": [
                    {"text": s.text, "problem": s.problem} for s in result.sentences if s.problem
                ],
                "shown": [],
            }
        )
        print(
            f"  {number:3d} {alert.level:13s} {alert.proposed}+{alert.other}: {result.mode}"
            f" {seconds:.1f} s"
        )

    # Judge afterwards, so that the two models are not swapped in and out for each alert.
    print(f"Judging with {args.judge} ...")
    for record, result, alert in zip(records, results, sample, strict=True):
        if result.mode != "generated":
            continue
        for s in result.sentences:
            if s.problem is not None:
                continue
            source = judge_source(alert, s.passage, result.evidence)
            verdict, why = judge(judge_chat, s.text, source)
            record["shown"].append(
                {
                    "text": s.text,
                    "passage": s.passage,
                    "quote": s.quote,
                    "source": source,
                    "supported": verdict,
                    "why": why,
                }
            )

    meta = {
        "date": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "model": args.model,
        "embed_model": args.embed_model,
        "judge": args.judge,
        "machine": args.machine,
        "passages": len(passages),
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(
        json.dumps({"meta": meta, "records": records}, ensure_ascii=False, indent=1)
    )
    text = report(records, meta)
    out.with_suffix(".md").write_text(text, encoding="utf-8")
    write_review(out, review(records))
    print("\n" + text)
    return 0


def report(records: list[dict], meta: dict) -> str:
    generated = [r for r in records if r["mode"] == "generated"]
    shown = [s for r in records for s in r["shown"]]
    judged = [s for s in shown if s["supported"] is not None]
    unsupported = [s for s in judged if not s["supported"]]
    dropped = [d for r in records for d in r["dropped"]]
    reasons: dict[str, int] = {}
    for r in records:
        if r["mode"] == "fallback":
            key = r["reason"].split(":")[0]
            reasons[key] = reasons.get(key, 0) + 1
    problems: dict[str, int] = {}
    for d in dropped:
        key = d["problem"].split(" (")[0]
        problems[key] = problems.get(key, 0) + 1
    rate = len(unsupported) / len(judged) if judged else math.nan
    times = sorted(r["seconds"] for r in generated) or [math.nan]
    lines = [
        "# Alert explanation evaluation (MED-33)",
        "",
        (
            f"{meta['date']}: model {meta['model']}, embeddings {meta['embed_model']}, judge "
            f"{meta['judge']}, {meta['machine']}; {len(records)} interaction alerts, "
            f"{meta['passages']} label passages."
        ),
        "",
        "| | Count |",
        "|---|---|",
        f"| Alerts with a generated explanation | {len(generated)} |",
        f"| Alerts shown the rule text (fallback) | {len(records) - len(generated)} |",
        f"| Sentences shown to the doctor | {len(shown)} |",
        f"| ... judged unsupported | {len(unsupported)} of {len(judged)} |",
        f"| Sentences dropped by the checks | {len(dropped)} |",
        "",
        (
            f"Unsupported statements among those shown: **{100 * rate:.1f} %** "
            f"(FR-32 target at most {100 * TARGET:.0f} %: "
            f"**{'met' if rate <= TARGET else 'not met'}**)."
        ),
        (
            f"Time per generated explanation: median {statistics.median(times):.1f} s, "
            f"max {times[-1]:.1f} s."
        ),
        "",
        "## Why the rule text was shown",
        "",
        *[f"- {k}: {v}" for k, v in sorted(reasons.items(), key=lambda kv: -kv[1])],
        "",
        "## Why sentences were dropped",
        "",
        *[f"- {k}: {v}" for k, v in sorted(problems.items(), key=lambda kv: -kv[1])],
        "",
        "## Sentences judged unsupported",
        "",
    ]
    for r in records:
        for s in r["shown"]:
            if s["supported"] is False:
                lines.append(
                    f"- {r['n']} ({r['alert']['proposed']} + {r['alert']['other']}): "
                    f"{s['text']} — {s['why']}"
                )
    return "\n".join(lines) + "\n"


def write_review(out: Path, text: str) -> Path:
    """Write the review sheet without overwriting one that exists: it may hold the team's
    marks. A new sheet then goes to `<out>-review-new.md`."""
    path = out.parent / f"{out.name}-review.md"
    if path.exists():
        path = out.parent / f"{out.name}-review-new.md"
        print(f"{out.name}-review.md exists and is kept; the new sheet is {path}")
    path.write_text(text, encoding="utf-8")
    return path


def review(records: list[dict]) -> str:
    """A sheet for checking the judge by hand."""
    lines = [
        "# Explanations for manual review (MED-33)",
        "",
        "For each sentence: is everything it says in the passage? Mark `ok` or `unsupported`.",
        "",
    ]
    for r in records:
        if not r["shown"]:
            continue
        a = r["alert"]
        lines += [f"## {r['n']}. {a['proposed']} + {a['other']} ({a['level']})", ""]
        for s in r["shown"]:
            verdict = {True: "supported", False: "UNSUPPORTED", None: "not judged"}
            lines += [
                f"**Sentence:** {s['text']}",
                f"**Quote:** {s['quote']}",
                f"**Passage {s['passage']}:** {s['source']}",
                f"**Judge:** {verdict[s['supported']]}. {s['why']}",
                "**Reviewer:** ",
                "",
            ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())

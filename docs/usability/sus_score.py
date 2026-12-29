"""SUS scores and task results of the MED-51 usability test (NFR-12).

    python3 docs/usability/sus_score.py docs/usability/responses.csv
    python3 docs/usability/sus_score.py docs/usability/responses.csv --markdown
    python3 docs/usability/sus_score.py --self-test

One row per participant (see responses-template.csv): id (D1… for the doctor's flow,
P1… for the patient's), group, experience, q1..q10 from 1 to 5, and for each task
tN_success (1, 0.5 or 0) and tN_seconds. Empty task cells are skipped. Only standard
library, so it runs anywhere.
"""

import csv
import math
import statistics
import sys

TARGET = 70
MIN_PARTICIPANTS = 5
TASKS = 5

# Two-sided 95 % t values for 1..30 degrees of freedom; beyond that 1.96 is close enough.
T95 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131,
       2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042]


def sus(answers: list[int]) -> float:
    """Brooke (1996): odd items answer - 1, even items 5 - answer, sum times 2.5."""
    if len(answers) != 10 or any(a not in (1, 2, 3, 4, 5) for a in answers):
        raise ValueError(f"10 answers from 1 to 5 expected, got {answers}")
    return 2.5 * sum(a - 1 if i % 2 == 0 else 5 - a for i, a in enumerate(answers))


def interval(values: list[float]) -> tuple[float, float, float, float]:
    """Mean, standard deviation and the 95 % confidence interval of the mean."""
    mean = statistics.fmean(values)
    if len(values) < 2:
        return mean, 0.0, mean, mean
    sd = statistics.stdev(values)
    t = T95[len(values) - 2] if len(values) - 1 <= len(T95) else 1.96
    half = t * sd / math.sqrt(len(values))
    return mean, sd, mean - half, mean + half


def read(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as handle:
        rows = [r for r in csv.DictReader(handle) if (r.get("id") or "").strip()]
    for row in rows:
        row["sus"] = sus([int(row[f"q{i}"]) for i in range(1, 11)])
    return rows


def flow(row: dict) -> str:
    return "patient" if row["id"].strip().upper().startswith("P") else "doctor"


def report(rows: list[dict], markdown: bool) -> str:
    lines = []
    for name in ("doctor", "patient"):
        group = [r for r in rows if flow(r) == name]
        if not group:
            continue
        scores = [r["sus"] for r in group]
        mean, sd, low, high = interval(scores)
        lines.append(f"{'### ' if markdown else ''}{name.capitalize()}'s flow: {len(group)} participant{'' if len(group) == 1 else 's'}")
        if markdown:
            lines += ["", "| Participant | Group | Experience | SUS |", "|---|---|---|---|"]
            lines += [f"| {r['id']} | {r['group']} | {r['experience']} | {r['sus']:.1f} |" for r in group]
            lines.append("")
        else:
            lines += [f"  {r['id']:<4} {r['group']:<10} {r['experience']:<6} SUS {r['sus']:5.1f}" for r in group]
        lines.append(f"SUS mean {mean:.1f}, SD {sd:.1f}, 95 % CI {low:.1f}–{high:.1f}, median {statistics.median(scores):.1f}")
        if name == "doctor":
            met = len(group) >= MIN_PARTICIPANTS and mean >= TARGET
            lines.append(f"NFR-12 (>= {MIN_PARTICIPANTS} participants, mean >= {TARGET}): {'met' if met else 'not met'}")
        lines.append("")
        if markdown:
            lines += ["| Task | Done | Success rate | Median time |", "|---|---|---|---|"]
        for task in range(1, TASKS + 1):
            done = [float(r[f"t{task}_success"]) for r in group if (r.get(f"t{task}_success") or "").strip()]
            times = [float(r[f"t{task}_seconds"]) for r in group if (r.get(f"t{task}_seconds") or "").strip()]
            if not done:
                continue
            rate = 100 * sum(done) / len(done)
            median = f"{statistics.median(times):.0f} s" if times else "—"
            lines.append(f"| T{task} | {len(done)} | {rate:.0f} % | {median} |" if markdown else f"  T{task}: success {rate:.0f} % of {len(done)}, median time {median}")
        lines.append("")
    return "\n".join(lines)


def self_test() -> None:
    assert sus([3] * 10) == 50
    assert sus([5, 1] * 5) == 100
    assert sus([1, 5] * 5) == 0
    assert sus([4, 2, 4, 2, 4, 2, 4, 2, 4, 2]) == 75
    mean, sd, _low, high = interval([70, 80, 90])
    assert mean == 80 and round(sd, 3) == 10 and round(high - mean, 2) == round(4.303 * 10 / math.sqrt(3), 2)
    try:
        sus([6] * 10)
    except ValueError:
        pass
    else:
        raise AssertionError("an answer of 6 must be refused")
    print("self-test passed")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    elif len(sys.argv) >= 2:
        print(report(read(sys.argv[1]), "--markdown" in sys.argv))
    else:
        print(__doc__)

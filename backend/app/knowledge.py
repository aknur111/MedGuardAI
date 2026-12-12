"""Loading the knowledge base: DDInter 2.0 interactions and drug label passages (MED-29).

Everything here is offline preparation (Section 7.3): the team's scripts read the
sources, and at run time the application reads only its own tables. Every rule and
every passage keeps its source, version and date (FR-28, NFR-10).

- Interactions come from DDInter 2.0 (CC BY-NC-SA 4.0). Its levels map to ours:
  Major -> critical, Moderate -> review, Minor -> informational. Pairs whose level DDInter
  marks as Unknown are not loaded by default: they would flood the doctor with alerts
  that nobody has rated (alert fatigue, Section 3.3).
- Label passages come from openFDA drug labels (public domain) and are cut into chunks
  with an embedding for retrieval (FR-32, MED-33).
- The curated starter rules of MED-20 stay for allergies, contraindications and dose
  ranges; a curated interaction rule is switched off when DDInter covers the same pair,
  so one conflict never gives two alerts.
"""

from __future__ import annotations

import csv
import hashlib
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import models as m
from .engine import curated
from .engine.types import Kind

DDINTER_SOURCE = "DDInter 2.0"
LABEL_SOURCE = "openFDA drug label"
EMBEDDING_DIMENSION = 1024  # bge-m3, chosen in MED-28

# DDInter and openFDA use US names for two of our substances.
SOURCE_NAMES = {"acetaminophen": "paracetamol", "albuterol": "salbutamol"}
US_NAMES = {ours: theirs for theirs, ours in SOURCE_NAMES.items()}

LEVELS = {
    "major": m.Severity.CRITICAL,
    "moderate": m.Severity.REVIEW,
    "minor": m.Severity.INFORMATIONAL,
}
RANK = {m.Severity.CRITICAL: 3, m.Severity.REVIEW: 2, m.Severity.INFORMATIONAL: 1}
DDINTER_COLUMNS = ("DDInterID_A", "Drug_A", "DDInterID_B", "Drug_B", "Level")
# How many active DDInter rules one load may switch off without being told to: up to
# MAX_DEACTIVATED_RULES, or up to MAX_DEACTIVATED_SHARE of them if that is more. A
# download that lost most of its rows (an error page, a truncated file) must not silently
# remove rules, or a critical pair could become "no findings" (NFR-04).
MAX_DEACTIVATED_SHARE = 0.10
MAX_DEACTIVATED_RULES = 5


class KnowledgeError(ValueError):
    """A source file or a load that cannot be trusted; nothing is changed."""


# Used when no curated text exists for a DDInter pair. The explanation of MED-33 adds the
# label passage; these lines only say what the source rating means.
GENERIC_TEXT = {
    m.Severity.CRITICAL: (
        "DDInter 2.0 rates this combination as a major interaction: the risk usually "
        "outweighs the benefit.",
        "Avoid the combination; if it is unavoidable, use the lowest dose and monitor closely.",
    ),
    m.Severity.REVIEW: (
        "DDInter 2.0 rates this combination as a moderate interaction: it can worsen the "
        "patient's condition or need a change of therapy.",
        "Use with caution: monitor the patient or adjust the dose.",
    ),
    m.Severity.INFORMATIONAL: (
        "DDInter 2.0 rates this combination as a minor interaction with limited clinical effect.",
        "No action is usually needed; be aware of the combination.",
    ),
}


def ingredient_name(source_name: str) -> str:
    name = source_name.strip().lower()
    return SOURCE_NAMES.get(name, name)


@dataclass(frozen=True)
class Pair:
    id_a: str
    drug_a: str
    id_b: str
    drug_b: str
    level: str

    @property
    def ingredients(self) -> frozenset[str]:
        return frozenset({self.drug_a, self.drug_b})

    @property
    def code(self) -> str:
        """A stable rule code from the DDInter identifiers, e.g. DDI-108-1951."""
        numbers = sorted(int(re.sub(r"\D", "", value) or 0) for value in (self.id_a, self.id_b))
        return f"DDI-{numbers[0]}-{numbers[1]}"


def read_ddinter(lines: Iterable[str], name: str = "DDInter file") -> list[Pair]:
    """Rows of a DDInter download file (DDInterID_A, Drug_A, DDInterID_B, Drug_B, Level).

    A file without these columns or without rows is refused: an empty answer or an HTML
    error page would otherwise read as "no interactions" and switch rules off.
    """
    reader = csv.DictReader(lines)
    missing = [column for column in DDINTER_COLUMNS if column not in (reader.fieldnames or [])]
    if missing:
        raise KnowledgeError(f"{name}: not a DDInter file, columns missing: {', '.join(missing)}")
    pairs = []
    for row in reader:
        if any(not (row.get(column) or "").strip() for column in DDINTER_COLUMNS):
            raise KnowledgeError(f"{name}: incomplete row {reader.line_num}")
        pairs.append(
            Pair(
                id_a=row["DDInterID_A"].strip(),
                drug_a=ingredient_name(row["Drug_A"]),
                id_b=row["DDInterID_B"].strip(),
                drug_b=ingredient_name(row["Drug_B"]),
                level=row["Level"].strip().lower(),
            )
        )
    if not pairs:
        raise KnowledgeError(f"{name}: no rows")
    return pairs


def select_pairs(
    pairs: Iterable[Pair], ingredients: set[str], *, include_unknown: bool = False
) -> dict[frozenset[str], Pair]:
    """Pairs of two substances we know, one per pair, rated levels only by default.

    When a pair appears more than once, the most severe rating wins; a rated row always
    wins over Unknown.
    """
    chosen: dict[frozenset[str], Pair] = {}

    def rank(pair: Pair) -> int:
        return RANK[LEVELS[pair.level]] if pair.level in LEVELS else 0

    for pair in pairs:
        if pair.drug_a == pair.drug_b or not pair.ingredients <= ingredients:
            continue
        if pair.level not in LEVELS and not (include_unknown and pair.level == "unknown"):
            continue
        current = chosen.get(pair.ingredients)
        if current is None or rank(pair) > rank(current):
            chosen[pair.ingredients] = pair
    return chosen


@dataclass
class LoadReport:
    added: int = 0
    updated: int = 0
    deactivated: int = 0
    by_level: dict[str, int] = field(default_factory=dict)
    curated_switched_off: list[str] = field(default_factory=list)
    # DDInter rules kept switched off because the curated rule of the pair is as severe
    # or more severe, or because the pair is Unknown in DDInter and curated by the team.
    ddinter_kept_off: list[str] = field(default_factory=list)


def _curated_interaction_levels() -> dict[frozenset[str], m.Severity]:
    return {
        frozenset({rule.ingredient, rule.other_ingredient}): m.Severity(rule.level)
        for rule in curated.RULES
        if rule.kind == Kind.INTERACTION
    }


def _drug_ids(session: Session) -> dict[str, int]:
    return {drug.ingredient: drug.id for drug in session.scalars(select(m.Drug))}


def _upsert_rule(session: Session, code: str, values: dict, report: LoadReport) -> m.Rule:
    rule = session.scalar(select(m.Rule).where(m.Rule.code == code))
    if rule is None:
        rule = m.Rule(code=code, **values)
        session.add(rule)
        report.added += 1
    else:
        changed = any(getattr(rule, key) != value for key, value in values.items())
        for key, value in values.items():
            setattr(rule, key, value)
        report.updated += changed
    return rule


def load_ddinter(
    session: Session,
    pairs: Iterable[Pair],
    *,
    version: str,
    released: date,
    include_unknown: bool = False,
    allow_mass_deactivation: bool = False,
) -> LoadReport:
    """Make the DDInter rules match this download. The caller commits.

    Rules of an earlier download that are not in this one are switched off, never
    deleted, because stored alerts point to them. If that would switch off more rules
    than the limit above, the load is refused unless `allow_mass_deactivation` is set.

    One pair gives one active rule. Each rule keeps its own level, text and source:
    - a rated DDInter pair replaces the curated rule of the pair only when DDInter rates
      it more severe; otherwise the curated rule stays and the DDInter rule is kept off;
    - an Unknown DDInter pair (with `include_unknown`) never replaces a curated rule.
    DDInter rules always use their own text (GENERIC_TEXT), never the team's.
    """
    drug_ids = _drug_ids(session)
    selected = select_pairs(pairs, set(drug_ids), include_unknown=include_unknown)
    curated_levels = _curated_interaction_levels()
    report = LoadReport()

    # Decide first, change nothing yet, so a refused load leaves the database as it was.
    replaces_curated: set[frozenset[str]] = set()
    plan: list[tuple[Pair, m.Severity, bool]] = []
    for ingredients, pair in sorted(selected.items(), key=lambda item: item[1].code):
        rated = pair.level in LEVELS
        severity = LEVELS.get(pair.level, m.Severity.INFORMATIONAL)
        curated_level = curated_levels.get(ingredients)
        if curated_level is None:
            active = True
        elif rated and RANK[severity] > RANK[curated_level]:
            active = True
            replaces_curated.add(ingredients)
        else:
            active = False
            report.ddinter_kept_off.append(pair.code)
        plan.append((pair, severity, active))

    loaded = {pair.code for pair, _, _ in plan}
    active_ddinter = list(
        session.scalars(
            select(m.Rule).where(m.Rule.source == DDINTER_SOURCE, m.Rule.active.is_(True))
        )
    )
    to_switch_off = [rule for rule in active_ddinter if rule.code not in loaded]
    limit = max(MAX_DEACTIVATED_RULES, MAX_DEACTIVATED_SHARE * len(active_ddinter))
    if len(to_switch_off) > limit and not allow_mass_deactivation:
        raise KnowledgeError(
            f"This load would switch off {len(to_switch_off)} of {len(active_ddinter)} active "
            "DDInter rules. Check the download; if it is right, load again with "
            "--allow-mass-deactivation."
        )

    for pair, severity, active in plan:
        first, second = sorted(pair.ingredients)
        mechanism, recommendation = GENERIC_TEXT[severity]
        _upsert_rule(
            session,
            pair.code,
            {
                "kind": m.RuleKind.INTERACTION,
                "severity": severity,
                "drug_id": drug_ids[first],
                "other_drug_id": drug_ids[second],
                "drug_class": None,
                "other_drug_class": None,
                "condition_code": None,
                "mechanism": mechanism,
                "recommendation": recommendation,
                "source": DDINTER_SOURCE,
                "source_version": version,
                "source_date": released,
                "active": active,
            },
            report,
        )
        report.by_level[severity.value] = report.by_level.get(severity.value, 0) + 1

    for rule in to_switch_off:
        rule.active = False
        report.deactivated += 1

    # A curated interaction stays unless DDInter rates the pair more severely.
    ingredient_of = {drug_id: name for name, drug_id in drug_ids.items()}
    for rule in session.scalars(
        select(m.Rule).where(
            m.Rule.kind == m.RuleKind.INTERACTION, m.Rule.source == curated.SOURCE.name
        )
    ):
        pair = frozenset({ingredient_of.get(rule.drug_id), ingredient_of.get(rule.other_drug_id)})
        replaced = pair in replaces_curated
        if rule.active == replaced:
            rule.active = not replaced
            if replaced:
                report.curated_switched_off.append(rule.code)
    session.flush()
    return report


def sync_curated(session: Session) -> LoadReport:
    """Bring the curated rules and adult dose ranges in the database up to the code.

    Unlike `seed_curated`, existing rules are updated, so a corrected level or text
    reaches databases that were seeded with an earlier version.
    """
    drug_ids = _drug_ids(session)
    report = LoadReport()
    for rule in curated.RULES:
        _upsert_rule(
            session,
            rule.code,
            {
                "kind": m.RuleKind(rule.kind),
                "severity": m.Severity(rule.level),
                "drug_id": drug_ids[rule.ingredient] if rule.ingredient else None,
                "other_drug_id": drug_ids[rule.other_ingredient] if rule.other_ingredient else None,
                "drug_class": rule.drug_class,
                "other_drug_class": rule.other_drug_class,
                "condition_code": rule.condition_code,
                "mechanism": rule.mechanism,
                "recommendation": rule.recommendation,
                "source": rule.source.name,
                "source_version": rule.source.version,
                "source_date": rule.source.date,
            },
            report,
        )
    for limit in curated.DOSE_LIMITS:
        row = session.scalar(
            select(m.DoseLimit).where(
                m.DoseLimit.drug_id == drug_ids[limit.ingredient],
                m.DoseLimit.min_age_years == limit.min_age_years,
            )
        )
        values = {
            "max_age_years": limit.max_age_years,
            "max_single_mg": limit.max_single_mg,
            "max_daily_mg": limit.max_daily_mg,
            "source": limit.source.name,
            "source_version": limit.source.version,
            "source_date": limit.source.date,
        }
        if row is None:
            session.add(
                m.DoseLimit(
                    drug_id=drug_ids[limit.ingredient], min_age_years=limit.min_age_years, **values
                )
            )
        else:
            for key, value in values.items():
                setattr(row, key, value)
    session.flush()
    return report


# ---------------------------------------------------------------- labels

LABEL_SECTIONS = (
    "boxed_warning",
    "contraindications",
    "warnings_and_cautions",
    "warnings",
    "drug_interactions",
)


@dataclass(frozen=True)
class LabelSection:
    ingredient: str
    section: str
    text: str
    set_id: str
    version: str
    effective: date

    @property
    def source_version(self) -> str:
        return f"{self.set_id[:36]} v{self.version}"[:50]

    @property
    def url(self) -> str:
        return f"https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?setid={self.set_id}"


def label_sections(ingredient: str, label: dict) -> list[LabelSection]:
    """The sections we use from one openFDA label result."""
    effective = label.get("effective_time", "")
    when = date(int(effective[:4]), int(effective[4:6]), int(effective[6:8]))
    found = []
    for section in LABEL_SECTIONS:
        text = " ".join(part.strip() for part in label.get(section, []) if part.strip())
        if text:
            found.append(
                LabelSection(
                    ingredient=ingredient,
                    section=section,
                    text=re.sub(r"\s+", " ", text),
                    set_id=label.get("set_id", ""),
                    version=str(label.get("version", "")),
                    effective=when,
                )
            )
    return found


def chunk(text: str, size: int = 900, overlap: int = 150) -> list[str]:
    """Cut a section into passages of about `size` characters on sentence boundaries."""
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        while len(sentence) > size:  # a very long sentence is cut hard
            if current:
                chunks.append(current)
                current = ""
            chunks.append(sentence[:size])
            sentence = sentence[size - overlap :]
        if current and len(current) + 1 + len(sentence) > size:
            chunks.append(current)
            tail = current[-overlap:]
            current = tail[tail.find(" ") + 1 :] if " " in tail else ""
        current = f"{current} {sentence}".strip() if current else sentence
    if current:
        chunks.append(current)
    return chunks


Embedder = Callable[[list[str]], list[list[float]]]


def load_labels(
    session: Session,
    sections: Iterable[LabelSection],
    embed: Embedder | None = None,
    checked: Iterable[str] = (),
) -> dict[str, int]:
    """Replace the label passages of every substance in `sections` or `checked`.

    `checked` names the substances whose label was looked up. One that has no sections
    this time (no label found, or none of the sections we use) loses its old passages, so
    retrieval never quotes a label that is no longer current. The caller commits.

    Without an embedder the passages are stored without vectors; running the loader again
    with Ollama available fills them in.
    """
    drug_ids = _drug_ids(session)
    by_drug: dict[str, list[LabelSection]] = {
        ingredient: [] for ingredient in checked if ingredient in drug_ids
    }
    for section in sections:
        if section.ingredient in drug_ids:
            by_drug.setdefault(section.ingredient, []).append(section)

    counts: dict[str, int] = {}
    for ingredient, items in sorted(by_drug.items()):
        drug_id = drug_ids[ingredient]
        session.execute(
            delete(m.LabelChunk).where(
                m.LabelChunk.drug_id == drug_id, m.LabelChunk.source == LABEL_SOURCE
            )
        )
        rows = [
            m.LabelChunk(
                drug_id=drug_id,
                section=item.section,
                content=passage,
                source=LABEL_SOURCE,
                source_version=item.source_version,
                source_date=item.effective,
                source_url=item.url,
                content_hash=hashlib.sha256(passage.encode()).hexdigest(),
            )
            for item in items
            for passage in chunk(item.text)
        ]
        if embed is not None and rows:
            vectors = embed([row.content for row in rows])
            if any(len(vector) != EMBEDDING_DIMENSION for vector in vectors):
                raise ValueError(f"Embeddings must have {EMBEDDING_DIMENSION} dimensions")
            for row, vector in zip(rows, vectors, strict=True):
                row.embedding = vector
        session.add_all(rows)
        counts[ingredient] = len(rows)
    session.flush()
    return counts


def nearest_passages(session: Session, vector: list[float], drug_ids: list[int], limit: int = 3):
    """Label passages of the given substances closest to `vector` (cosine distance)."""
    distance = m.LabelChunk.embedding.cosine_distance(vector)
    query = (
        select(m.LabelChunk, distance.label("distance"))
        .where(m.LabelChunk.drug_id.in_(drug_ids), m.LabelChunk.embedding.is_not(None))
        .order_by(distance)
        .limit(limit)
    )
    return list(session.execute(query))

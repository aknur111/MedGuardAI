"""Explanations of alerts for the doctor (MED-33, FR-32).

`POST /alerts/{id}/explanation` returns the stored explanation of an alert or makes it:
label passages of the two substances are retrieved, the local model writes a short text
citing them, and every sentence is checked (see `app.explanation`). The alert itself is
never changed (NFR-03). When the model is not running, the rule text is returned and
nothing is stored, so a later call can still produce the explanation.

Generated explanations are off unless `GENERATED_EXPLANATIONS=true` (FR-32 is not met
yet, see docs/explanations.md). While they are off the rule text is returned, the model
is not called, nothing is stored and stored explanations are not shown.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit, explanation, extraction, knowledge
from app.api.deps import SessionDep
from app.api.patients import accessible_patient
from app.api.prescriptions import DoctorUser
from app.config import get_settings
from app.models import (
    Alert,
    AlertExplanation,
    Drug,
    DrugName,
    LabelChunk,
    Prescription,
    Rule,
    RuleKind,
)

router = APIRouter(tags=["safety check"])

GENERATION_OFF = "Generated explanations are turned off (GENERATED_EXPLANATIONS)"
GENERIC_MECHANISMS = {mechanism for mechanism, _ in knowledge.GENERIC_TEXT.values()}


@dataclass(frozen=True)
class Models:
    chat: extraction.Chat
    embed: explanation.Embed
    name: str


def get_models() -> Models:
    """The language and embedding models; tests replace them with fakes."""
    settings = get_settings()
    return Models(
        chat=extraction.ollama_chat(
            settings.ollama_url, settings.llm_model, settings.llm_timeout_seconds
        ),
        embed=explanation.ollama_embed(settings.ollama_url, settings.embed_model),
        name=settings.llm_model,
    )


ModelsDep = Annotated[Models, Depends(get_models)]


class PassageOut(BaseModel):
    id: int | None
    ingredient: str
    section: str
    source: str
    url: str | None
    text: str


class ExplanationOut(BaseModel):
    alert_id: int
    # "generated": checked text from the model; "fallback": the rule text.
    mode: str
    text: str
    reason: str | None
    model: str
    passages: list[PassageOut]
    # False when the model could not be reached; the text is then not stored.
    stored: bool
    created_at: datetime | None


def alert_facts(
    session: Session, alert: Alert, prescription: Prescription
) -> explanation.AlertFacts:
    proposed = session.get(Drug, prescription.drug_id).ingredient
    other = None
    if alert.kind in (RuleKind.INTERACTION, RuleKind.DUPLICATION):
        rule = session.get(Rule, alert.rule_id) if alert.rule_id else None
        candidates = [rule.drug_id, rule.other_drug_id] if rule else []
        ingredients = [session.get(Drug, i).ingredient for i in candidates if i is not None]
        other = next((i for i in ingredients if i != proposed), None)
        if other is None:
            other = session.scalar(
                select(Drug.ingredient).where(Drug.ingredient == alert.conflicting_item.lower())
            )
    return explanation.AlertFacts(
        kind=alert.kind.value,
        level=alert.severity.value,
        proposed=proposed,
        conflicting=alert.conflicting_item,
        other=other,
        mechanism=alert.mechanism,
        recommendation=alert.recommendation,
        generic_rule=alert.mechanism in GENERIC_MECHANISMS,
    )


def retrieve(session: Session, facts: explanation.AlertFacts, embed: explanation.Embed):
    ingredients = [facts.proposed] + ([facts.other] if facts.other else [])
    drugs = dict(
        session.execute(
            select(Drug.id, Drug.ingredient).where(Drug.ingredient.in_(ingredients))
        ).all()
    )
    vector = embed([explanation.query_text(facts)])[0]
    rows = knowledge.nearest_passages(session, vector, list(drugs), limit=explanation.CANDIDATES)
    return [
        explanation.Passage(
            text=chunk.content,
            id=chunk.id,
            ingredient=drugs[chunk.drug_id],
            section=chunk.section,
            source=f"{chunk.source} {chunk.source_version}",
            url=chunk.source_url,
            distance=float(distance),
        )
        for chunk, distance in rows
    ]


def medicine_names(session: Session) -> dict[str, str]:
    """Every name of our medicines that a sentence may use: Latin, Russian generic and the
    brands in the database. The evaluation uses the same names (ai/eval/explanations.py)."""
    names = {d.ingredient: d.ingredient for d in session.scalars(select(Drug))}
    names |= {
        russian: ingredient
        for ingredient, russian in explanation.RUSSIAN_NAMES.items()
        if ingredient in names
    }
    for name, ingredient in session.execute(
        select(DrugName.name, Drug.ingredient).join(Drug, Drug.id == DrugName.drug_id)
    ):
        names[name.lower()] = ingredient
    return names


def _passage_out(chunk: LabelChunk, ingredient: str) -> PassageOut:
    return PassageOut(
        id=chunk.id,
        ingredient=ingredient,
        section=chunk.section,
        source=f"{chunk.source} {chunk.source_version}",
        url=chunk.source_url,
        text=chunk.content,
    )


def explanation_out(session: Session, row: AlertExplanation) -> ExplanationOut:
    passages = []
    for chunk in session.scalars(select(LabelChunk).where(LabelChunk.id.in_(row.passage_ids))):
        passages.append(_passage_out(chunk, session.get(Drug, chunk.drug_id).ingredient))
    return ExplanationOut(
        alert_id=row.alert_id,
        mode=row.mode,
        text=row.text,
        reason=row.reason,
        model=row.model,
        passages=passages,
        stored=True,
        created_at=row.created_at,
    )


@router.post("/alerts/{alert_id}/explanation", response_model=ExplanationOut)
def explain_alert(
    alert_id: int, user: DoctorUser, session: SessionDep, models: ModelsDep
) -> ExplanationOut:
    alert = session.get(Alert, alert_id)
    prescription = session.get(Prescription, alert.prescription_id) if alert else None
    if prescription is None:
        raise HTTPException(403, "No access to this alert")  # same answer as no access
    accessible_patient(prescription.patient_id, user, session)

    if not get_settings().generated_explanations:
        facts = alert_facts(session, alert, prescription)
        audit.record(session, user, "explain_alert", object_type="alert", object_id=alert.id)
        session.commit()
        return ExplanationOut(
            alert_id=alert.id,
            mode="fallback",
            text=facts.rule_text,
            reason=GENERATION_OFF,
            model="",
            passages=[],
            stored=False,
            created_at=None,
        )

    stored = session.scalar(select(AlertExplanation).where(AlertExplanation.alert_id == alert.id))
    if stored is not None:
        return explanation_out(session, stored)

    facts = alert_facts(session, alert, prescription)
    try:
        passages = retrieve(session, facts, models.embed)
        result = explanation.explain(
            facts,
            passages,
            models.chat,
            model=models.name,
            names=medicine_names(session),
            similarity=explanation.similarity_from(models.embed),
        )
        unavailable = result.unavailable
    except extraction.ModelUnavailable as error:  # the embedding model
        result = explanation.fallback(facts, str(error), model=models.name)
        unavailable = True

    audit.record(
        session,
        user,
        "explain_alert",
        object_type="alert",
        object_id=alert.id,
        success=not unavailable,
    )
    if unavailable:
        session.commit()
        return ExplanationOut(
            alert_id=alert.id,
            mode="fallback",
            text=result.text,
            reason=result.reason,
            model=models.name,
            passages=[],
            stored=False,
            created_at=None,
        )

    row = AlertExplanation(
        alert_id=alert.id,
        mode=result.mode,
        text=result.text,
        reason=(result.reason or "")[:300] or None,
        model=models.name,
        passage_ids=[p.id for p in result.cited if p.id is not None],
        sentences=[
            {
                "text": s.text,
                # None: the rule text; otherwise the label_chunks id of the passage.
                "passage_id": result.evidence[s.passage - 1].id
                if 1 <= s.passage <= len(result.evidence)
                else None,
                "quote": s.quote,
                "problem": s.problem,
            }
            for s in result.sentences
        ],
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return explanation_out(session, row)

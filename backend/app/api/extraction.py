"""Entity suggestions from the visit note (MED-34, FR-17, FR-18).

`POST /visits/{id}/extract` runs the local model on the latest note text and stores the
suggestions. Nothing reaches the history here: the doctor answers each suggestion with
`POST /visits/{id}/entities`, giving its `suggestion_id`.
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit, extraction, icd10
from app.api.deps import SessionDep
from app.api.visits import DoctorUser, OwnVisit
from app.config import get_settings
from app.models import Drug, DrugName, EntitySuggestion, VisitVersion

router = APIRouter(tags=["visit record"])


def get_chat() -> extraction.Chat:
    """The model call; tests replace it with a fake."""
    settings = get_settings()
    return extraction.ollama_chat(
        settings.ollama_url,
        settings.llm_model,
        settings.llm_timeout_seconds,
        settings.ollama_allowed_hosts,
    )


ChatDep = Annotated[extraction.Chat, Depends(get_chat)]


class SuggestionOut(BaseModel):
    id: int
    kind: str
    entry_kind: str
    text: str
    dose: str | None
    frequency: str | None
    drug_id: int | None
    code: str | None
    code_name: str | None
    # False for a medicine or allergy that could not be mapped to a substance (FR-19).
    mapped: bool
    decision: str
    created_at: datetime


class ExtractionOut(BaseModel):
    visit_id: int
    visit_version: int
    available: bool
    error: str | None
    model: str
    seconds: float
    suggestions: list[SuggestionOut]
    # Shown to the doctor as "not used": negated mentions such as "аллергии отрицает".
    negated: list[str]


def drug_names(session: Session) -> dict[str, int]:
    names = {extraction.normalise(d.ingredient): d.id for d in session.scalars(select(Drug))}
    for row in session.scalars(select(DrugName)):
        names[extraction.normalise(row.name)] = row.drug_id
    return {name: drug_id for name, drug_id in names.items() if name}


def class_representative(session: Session, drug_class: str) -> int | None:
    """A drug of the class, so that a group allergy carries the class to the engine."""
    query = select(Drug.id).where(Drug.drug_class == drug_class).order_by(Drug.id).limit(1)
    return session.scalar(query)


def condition_code(text: str) -> str | None:
    """The ICD-10 code whose Russian name is written in the text, most specific first."""
    plain = extraction.normalise(text)
    matches = [
        (code, name) for code, name in icd10.NAMES.items() if extraction.normalise(name) in plain
    ]
    return max(matches, key=lambda item: (len(item[1]), len(item[0])))[0] if matches else None


def suggestion_out(row: EntitySuggestion) -> SuggestionOut:
    entry_kind = extraction.ENTRY_KIND[row.kind]
    return SuggestionOut(
        id=row.id,
        kind=row.kind,
        entry_kind=entry_kind,
        text=row.text,
        dose=row.dose,
        frequency=row.frequency,
        drug_id=row.drug_id,
        code=row.code,
        code_name=icd10.name_of(row.code),
        mapped=row.drug_id is not None or entry_kind not in ("medication", "allergy"),
        decision=row.decision,
        created_at=row.created_at,
    )


@router.post("/visits/{visit_id}/extract", response_model=ExtractionOut)
def extract_entities(
    visit: OwnVisit, user: DoctorUser, session: SessionDep, chat: ChatDep
) -> ExtractionOut:
    """Suggest entities for the latest version of the note. Earlier pending ones are kept."""
    version = (
        session.scalar(
            select(func.max(VisitVersion.version)).where(VisitVersion.visit_id == visit.id)
        )
        or 1
    )
    model = get_settings().llm_model
    result = extraction.extract(visit.note, chat, model=model)

    names = drug_names(session)
    rows = []
    for entity in result.entities:
        drug_id = code = None
        if entity.kind in ("medication", "allergy"):
            drug_id = extraction.match_drug(entity.text, names)
            if drug_id is None and entity.kind == "allergy":
                group = extraction.match_group(entity.text)
                drug_id = class_representative(session, group) if group else None
        if entity.kind == "condition":
            code = condition_code(entity.text)
        rows.append(
            EntitySuggestion(
                visit_id=visit.id,
                visit_version=version,
                model=model,
                kind=entity.kind,
                text=entity.text,
                dose=entity.dose,
                frequency=entity.frequency,
                drug_id=drug_id,
                code=code,
            )
        )
    session.add_all(rows)
    session.flush()
    # The journal says that extraction ran, never what it found (NFR-09).
    audit.record(
        session,
        user,
        "extract_entities",
        object_type="visit",
        object_id=visit.id,
        success=result.error is None,
    )
    session.commit()
    return ExtractionOut(
        visit_id=visit.id,
        visit_version=version,
        available=result.error is None,
        error=result.error,
        model=model,
        seconds=round(result.seconds, 2),
        suggestions=[suggestion_out(row) for row in rows],
        negated=[entity.text for entity in result.negated],
    )

"""Written names to the codes the safety engine uses (MED-31, MED-34).

Used both for the model's suggestions and for entities the doctor adds or edits by hand,
so a medicine typed by the doctor is recognised the same way as a suggested one.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import extraction, icd10
from app.models import Drug, DrugName


def drug_names(session: Session) -> dict[str, int]:
    names = {extraction.normalise(d.ingredient): d.id for d in session.scalars(select(Drug))}
    for row in session.scalars(select(DrugName)):
        names[extraction.normalise(row.name)] = row.drug_id
    return {name: drug_id for name, drug_id in names.items() if name}


def class_representative(session: Session, drug_class: str) -> int | None:
    """A drug of the class, so that a group allergy carries the class to the engine."""
    query = select(Drug.id).where(Drug.drug_class == drug_class).order_by(Drug.id).limit(1)
    return session.scalar(query)


def drug_for(session: Session, text: str, names: dict[str, int], *, allergy: bool) -> int | None:
    """The substance written in `text`; for an allergy also a drug group ("на пенициллины")."""
    drug_id = extraction.match_drug(text, names)
    if drug_id is None and allergy:
        group = extraction.match_group(text)
        drug_id = class_representative(session, group) if group else None
    return drug_id


def condition_code(text: str) -> str | None:
    return icd10.code_for(text)

"""Search of medicines by brand, Russian generic or Latin name (FR-20).

The names come from the drug_names table (MED-31). The search is for the doctor's
prescription screen (MED-36), which needs a `drug_id` for POST /patients/{id}/prescriptions.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select

from app.api.deps import SessionDep, require_roles
from app.drug_names import NAMES
from app.extraction import _words
from app.models import Drug, DrugName, Role, User

router = APIRouter(tags=["reference"])


class DrugOut(BaseModel):
    id: int
    ingredient: str
    # The Russian generic name, or the ingredient when there is none.
    name: str
    drug_class: str | None
    # The name the query matched, e.g. the brand "Нурофен" for ibuprofen.
    matched: str
    brands: list[str]


def _rank(query: list[str], name: str) -> int | None:
    """0 for the whole name, 1 when the name starts with the query, 2 when every word
    of the query starts a word of the name; None when it does not match."""
    words = _words(name)
    if not words:
        return None
    if words == query:
        return 0
    if all(any(w.startswith(q) for w in words) for q in query):
        return 1 if words[0].startswith(query[0]) else 2
    return None


@router.get("/drugs", response_model=list[DrugOut])
def search_drugs(
    user: Annotated[User, Depends(require_roles(Role.DOCTOR))],
    session: SessionDep,
    q: Annotated[str, Query(max_length=100)] = "",
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> list[DrugOut]:
    """Every word of `q` must start a word of one of the drug's names; case and ё/е do
    not matter. An empty query lists the drugs by name."""
    drugs = {drug.id: drug for drug in session.scalars(select(Drug))}
    names: dict[int, list[DrugName]] = {}
    for row in session.scalars(select(DrugName).order_by(DrugName.name)):
        names.setdefault(row.drug_id, []).append(row)

    query = _words(q)
    found: list[tuple[int, str, DrugOut]] = []
    for drug in drugs.values():
        generic = NAMES.get(drug.ingredient, (drug.ingredient, []))[0]
        rows = names.get(drug.id, [])
        candidates = [(drug.ingredient, False), (generic, False)]
        candidates += [(r.name, r.is_brand) for r in rows]
        best: tuple[int, str] | None = None
        if not query:
            best = (0, generic)
        else:
            for name, is_brand in candidates:
                rank = _rank(query, name)
                # A generic name wins over a brand of the same rank.
                if rank is not None and (best is None or (rank, is_brand) < (best[0], False)):
                    best = (rank, name)
        if best is None:
            continue
        found.append(
            (
                best[0],
                generic,
                DrugOut(
                    id=drug.id,
                    ingredient=drug.ingredient,
                    name=generic,
                    drug_class=drug.drug_class,
                    matched=best[1],
                    brands=[r.name for r in rows if r.is_brand],
                ),
            )
        )
    found.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in found[:limit]]

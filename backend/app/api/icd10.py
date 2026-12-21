"""Search of diagnoses by code or name (FR-08)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app import icd10
from app.api.deps import require_roles
from app.models import Role, User

router = APIRouter(tags=["reference"])


class DiagnosisOut(BaseModel):
    code: str
    name: str


@router.get("/icd10", response_model=list[DiagnosisOut])
def search_diagnoses(
    user: Annotated[User, Depends(require_roles(Role.DOCTOR, Role.PATIENT))],
    query: Annotated[str, Query(min_length=2, max_length=100)],
) -> list[DiagnosisOut]:
    return [DiagnosisOut(code=code, name=name) for code, name in icd10.search(query)]

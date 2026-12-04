"""Login and event journals for the administrator (FR-41 to FR-43).

A row names the user only by a pseudonym and says what kind of action happened to what
kind of object. Object identifiers are never returned, so a row cannot be followed into
a patient's record.
"""

import csv
import hashlib
import hmac
import io
from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.api.admin import AdminUser, clinic_users
from app.api.deps import SESSION_HEADER, SessionDep
from app.api.slots import LOCAL, day_bounds
from app.config import get_settings
from app.models import AuditEvent, Role

router = APIRouter(prefix="/admin/journal", tags=["administrator"])

EXPORT_LIMIT = 10_000


class LoginRow(BaseModel):
    time: datetime
    # Empty for a sign-in attempt with a login that does not exist.
    user: str | None
    role: Role | None
    result: Literal["success", "failure"]


class EventRow(BaseModel):
    time: datetime
    user: str | None
    role: Role | None
    action: str
    object_type: str | None
    result: Literal["success", "failure"]


@dataclass
class Filters:
    clinic_id: int | None = None
    role: Role | None = None
    date_from: date | None = None
    date_to: date | None = None
    result: Literal["success", "failure"] | None = None


FilterDep = Annotated[Filters, Depends()]
Limit = Annotated[int, Query(ge=1, le=1000)]
Offset = Annotated[int, Query(ge=0)]


def pseudonym(user_id: int | None) -> str | None:
    """The same user always gets the same tag; it cannot be turned back without the key."""
    if user_id is None:
        return None
    key = get_settings().jwt_secret.encode()
    return "u-" + hmac.new(key, f"journal:{user_id}".encode(), hashlib.sha256).hexdigest()[:10]


def _events(filters: Filters):
    """Newest first. Days are counted in the local time of the clinics."""
    query = select(AuditEvent).order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc())
    if filters.clinic_id is not None:
        query = query.where(AuditEvent.user_id.in_(clinic_users(filters.clinic_id)))
    if filters.role is not None:
        query = query.where(AuditEvent.role == filters.role)
    if filters.date_from is not None:
        query = query.where(AuditEvent.occurred_at >= day_bounds(filters.date_from)[0])
    if filters.date_to is not None:
        query = query.where(AuditEvent.occurred_at < day_bounds(filters.date_to)[1])
    if filters.result is not None:
        query = query.where(AuditEvent.success == (filters.result == "success"))
    return query


def _common(event: AuditEvent) -> dict:
    return {
        "time": event.occurred_at.astimezone(LOCAL),
        "user": pseudonym(event.user_id),
        "role": event.role,
        "result": "success" if event.success else "failure",
    }


def _login_rows(session: Session, filters: Filters, limit: int, offset: int) -> list[LoginRow]:
    query = _events(filters).where(AuditEvent.action == "sign_in").limit(limit).offset(offset)
    return [LoginRow(**_common(event)) for event in session.scalars(query)]


def _event_rows(session: Session, filters: Filters, limit: int, offset: int) -> list[EventRow]:
    query = _events(filters).limit(limit).offset(offset)
    return [
        EventRow(**_common(event), action=event.action, object_type=event.object_type)
        for event in session.scalars(query)
    ]


def _csv(model: type[BaseModel], rows: list, name: str, session_token: str) -> Response:
    """The same columns and values as the screen."""
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=list(model.model_fields), lineterminator="\n")
    writer.writeheader()
    writer.writerows(row.model_dump(mode="json") for row in rows)
    return Response(
        text.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{name}.csv"',
            SESSION_HEADER: session_token,
        },
    )


@router.get("/logins", response_model=list[LoginRow])
def login_journal(
    user: AdminUser, session: SessionDep, filters: FilterDep, limit: Limit = 200, offset: Offset = 0
) -> list[LoginRow]:
    return _login_rows(session, filters, limit, offset)


@router.get("/events", response_model=list[EventRow])
def event_journal(
    user: AdminUser, session: SessionDep, filters: FilterDep, limit: Limit = 200, offset: Offset = 0
) -> list[EventRow]:
    return _event_rows(session, filters, limit, offset)


@router.get("/logins.csv", response_class=Response)
def export_logins(
    user: AdminUser, session: SessionDep, filters: FilterDep, response: Response
) -> Response:
    rows = _login_rows(session, filters, EXPORT_LIMIT, 0)
    audit.record(session, user, "export_journal", object_type="login_journal")
    session.commit()
    return _csv(LoginRow, rows, "login-journal", response.headers[SESSION_HEADER])


@router.get("/events.csv", response_class=Response)
def export_events(
    user: AdminUser, session: SessionDep, filters: FilterDep, response: Response
) -> Response:
    rows = _event_rows(session, filters, EXPORT_LIMIT, 0)
    audit.record(session, user, "export_journal", object_type="event_journal")
    session.commit()
    return _csv(EventRow, rows, "event-journal", response.headers[SESSION_HEADER])

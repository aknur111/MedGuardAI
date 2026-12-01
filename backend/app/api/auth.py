"""Sign-in and sign-out (UC-01, FR-01)."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app import audit
from app.api.deps import CurrentUser, SessionDep
from app.config import get_settings
from app.models import Role, User
from app.security import DUMMY_HASH, create_token, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])

# One message for every failure, so the answer does not reveal which logins exist.
LOGIN_FAILED = "Wrong login or password, or the account is temporarily locked"


class LoginIn(BaseModel):
    login: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: Role


class UserOut(BaseModel):
    id: int
    login: str
    role: Role


def _register_failure(user: User, now: datetime) -> None:
    settings = get_settings()
    if user.locked_until is not None:  # an earlier lock has expired
        user.failed_attempts, user.locked_until = 0, None
    user.failed_attempts += 1
    if user.failed_attempts >= settings.max_failed_logins:
        user.locked_until = now + timedelta(minutes=settings.lock_minutes)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, session: SessionDep) -> TokenOut:
    # The row lock keeps parallel attempts from skipping the failure counter.
    user = session.scalar(select(User).where(User.login == body.login).with_for_update())
    now = datetime.now(UTC)
    locked = user is not None and user.locked_until is not None and user.locked_until > now
    password_ok = verify_password(user.password_hash if user else DUMMY_HASH, body.password)

    if user is None or locked or not password_ok or not user.is_active:
        if user is not None and not locked and not password_ok:
            _register_failure(user, now)
        audit.record(session, user, "sign_in", success=False)
        session.commit()
        raise HTTPException(401, LOGIN_FAILED)

    user.failed_attempts, user.locked_until = 0, None
    audit.record(session, user, "sign_in")
    token = TokenOut(access_token=create_token(user.id, user.token_version), role=user.role)
    session.commit()
    return token


@router.post("/logout", status_code=204)
def logout(user: CurrentUser, session: SessionDep) -> Response:
    user.token_version += 1
    audit.record(session, user, "sign_out")
    session.commit()
    # A new Response object, so no refreshed session token is sent back.
    return Response(status_code=204)


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return UserOut(id=user.id, login=user.login, role=user.role)

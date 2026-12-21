"""Sign-in and sign-out (UC-01, FR-01)."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import audit
from app.api.deps import CurrentUser, SessionDep
from app.api.profile import DUPLICATE, ProfileIn, phone_is_taken
from app.config import get_settings
from app.models import Patient, Role, User
from app.security import DUMMY_HASH, create_token, hash_password, verify_password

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
    # Set for patients, so that the client can address the own record.
    patient_id: int | None = None


class RegisterIn(ProfileIn):
    login: str = Field(min_length=3, max_length=120, pattern=r"^[A-Za-z0-9._@+-]+$")
    password: str = Field(min_length=8, max_length=128)


class RegisteredOut(TokenOut):
    patient_id: int


@router.post("/register", response_model=RegisteredOut, status_code=201)
def register(body: RegisterIn, session: SessionDep) -> RegisteredOut:
    """UC-02: a person who is not in the database creates an account and a profile."""
    taken = session.scalar(select(User.id).where(User.login == body.login)) is not None
    if taken or phone_is_taken(session, body.phone):
        raise HTTPException(409, DUPLICATE)
    user = User(login=body.login, password_hash=hash_password(body.password), role=Role.PATIENT)
    session.add(user)
    try:
        session.flush()
        patient = Patient(
            user_id=user.id,
            full_name=body.full_name,
            birth_date=body.birth_date,
            sex=body.sex,
            phone=body.phone,
        )
        session.add(patient)
        session.flush()
    except IntegrityError as error:  # the same login or phone arrived at the same moment
        raise HTTPException(409, DUPLICATE) from error
    audit.record(session, user, "register", object_type="patient", object_id=patient.id)
    out = RegisteredOut(
        access_token=create_token(user.id, user.token_version),
        role=user.role,
        patient_id=patient.id,
    )
    session.commit()
    return out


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
def me(user: CurrentUser, session: SessionDep) -> UserOut:
    patient_id = session.scalar(select(Patient.id).where(Patient.user_id == user.id))
    return UserOut(id=user.id, login=user.login, role=user.role, patient_id=patient_id)

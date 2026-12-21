"""Server-side authentication and role checks used by the endpoints (NFR-07)."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Role, User
from app.security import create_token, decode_token

# Sent with every authenticated response. The client keeps the newest token, so the
# session ends only after a period without requests.
SESSION_HEADER = "X-Session-Token"

_bearer = HTTPBearer(auto_error=False)

SessionDep = Annotated[Session, Depends(get_session)]


def get_current_user(
    response: Response,
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    claims = decode_token(credentials.credentials) if credentials else None
    user = session.get(User, claims[0]) if claims else None
    if user is None or not user.is_active or user.token_version != claims[1]:
        raise HTTPException(401, "Not signed in", headers={"WWW-Authenticate": "Bearer"})
    response.headers[SESSION_HEADER] = create_token(user.id, user.token_version)
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: Role) -> Callable[[User], User]:
    def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(403, "Not allowed for this role")
        return user

    return check

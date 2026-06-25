from __future__ import annotations

from typing import Annotated, Iterator

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from . import security
from .models import User

bearer = HTTPBearer(auto_error=False, description="Access token from /auth/login")


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as s:
        yield s


SessionDep = Annotated[Session, Depends(get_session)]


def current_user(request: Request, session: SessionDep, cred: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> User:
    unauth = HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    if cred is None:
        raise unauth
    uid = security.decode_access_token(cred.credentials, request.app.state.settings.secret_key)
    if uid is None:
        raise unauth
    user = session.get(User, uid)
    if user is None:
        raise unauth
    return user


UserDep = Annotated[User, Depends(current_user)]

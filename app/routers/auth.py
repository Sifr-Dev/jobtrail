from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .. import security
from ..deps import SessionDep, UserDep
from ..models import RefreshToken, User, now
from ..schemas import Credentials, Problem, RefreshIn, TokenPair, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])

# One precomputed hash so a login for an unknown email takes about as long as a real one.
_DUMMY = security.hash_password("not-a-real-password")


def _issue(request: Request, session, user: User) -> TokenPair:
    s = request.app.state.settings
    raw, digest = security.new_refresh_token()
    session.add(RefreshToken(user_id=user.id, token_hash=digest, expires_at=now() + timedelta(days=s.refresh_days)))
    session.commit()
    return TokenPair(access_token=security.make_access_token(user.id, s.secret_key, s.access_minutes), refresh_token=raw)


@router.post("/register", response_model=UserOut, status_code=201, responses={409: {"model": Problem}})
def register(body: Credentials, session: SessionDep):
    user = User(email=body.email.lower(), password_hash=security.hash_password(body.password))
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "That email is already registered")
    return user


@router.post("/login", response_model=TokenPair, responses={401: {"model": Problem}})
def login(body: Credentials, request: Request, session: SessionDep):
    user = session.scalar(select(User).where(User.email == body.email.lower()))
    ok = security.verify_password(body.password, user.password_hash if user else _DUMMY)
    if not user or not ok:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password")
    return _issue(request, session, user)


@router.post("/refresh", response_model=TokenPair, responses={401: {"model": Problem}})
def refresh(body: RefreshIn, request: Request, session: SessionDep):
    """Rotate: the presented refresh token is revoked and a new pair is issued. Reusing a revoked token revokes the whole family for that user."""
    row = session.scalar(select(RefreshToken).where(RefreshToken.token_hash == security.hash_refresh(body.refresh_token)))
    bad = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
    if row is None:
        raise bad
    if row.revoked_at is not None:
        for t in session.scalars(select(RefreshToken).where(RefreshToken.user_id == row.user_id, RefreshToken.revoked_at.is_(None))):
            t.revoked_at = now()
        session.commit()
        raise bad
    exp = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=now().tzinfo)
    if exp < now():
        raise bad
    row.revoked_at = now()
    user = session.get(User, row.user_id)
    return _issue(request, session, user)


@router.post("/logout", status_code=204)
def logout(body: RefreshIn, session: SessionDep, user: UserDep):
    row = session.scalar(select(RefreshToken).where(RefreshToken.token_hash == security.hash_refresh(body.refresh_token), RefreshToken.user_id == user.id))
    if row and row.revoked_at is None:
        row.revoked_at = now()
        session.commit()


@router.get("/me", response_model=UserOut)
def me(user: UserDep):
    return user

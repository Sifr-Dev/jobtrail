from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ..deps import SessionDep, UserDep
from ..models import Application, StatusEvent, now
from ..schemas import TRANSITIONS, ApplicationDetail, ApplicationIn, ApplicationOut, ApplicationPatch, Page, Problem, Status

router = APIRouter(prefix="/applications", tags=["applications"])


def _own(session, user, app_id: int) -> Application:
    # Filtering by owner in the query means another user's id looks the same as a missing one.
    a = session.scalar(select(Application).where(Application.id == app_id, Application.owner_id == user.id))
    if a is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Application not found")
    return a


def _out(a: Application) -> dict:
    return {**{k: getattr(a, k) for k in ("id", "company", "role", "url", "status", "notes", "created_at", "updated_at")},
            "link_alive": None if a.link_alive is None else bool(a.link_alive)}


@router.post("", response_model=ApplicationOut, status_code=201, responses={409: {"model": Problem}})
def create(body: ApplicationIn, session: SessionDep, user: UserDep):
    a = Application(owner_id=user.id, company=body.company, role=body.role, url=body.url, notes=body.notes)
    a.events.append(StatusEvent(from_status=None, to_status="saved"))
    session.add(a)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "You already track this company and role")
    return _out(a)


@router.get("", response_model=Page)
def list_(
    session: SessionDep,
    user: UserDep,
    status_: Annotated[Status | None, Query(alias="status")] = None,
    q: Annotated[str | None, Query(max_length=100, description="Substring of company or role")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    where = [Application.owner_id == user.id]
    if status_:
        where.append(Application.status == status_)
    if q:
        like = f"%{q.lower()}%"
        where.append(func.lower(Application.company).like(like) | func.lower(Application.role).like(like))
    total = session.scalar(select(func.count()).select_from(Application).where(*where)) or 0
    rows = session.scalars(select(Application).where(*where).order_by(Application.updated_at.desc(), Application.id.desc()).limit(limit).offset(offset)).all()
    return {"items": [_out(a) for a in rows], "total": total, "limit": limit, "offset": offset}


@router.get("/{app_id}", response_model=ApplicationDetail, responses={404: {"model": Problem}})
def get(app_id: int, session: SessionDep, user: UserDep):
    a = _own(session, user, app_id)
    return {**_out(a), "events": a.events}


@router.patch("/{app_id}", response_model=ApplicationOut, responses={404: {"model": Problem}, 422: {"model": Problem}})
def patch(app_id: int, body: ApplicationPatch, session: SessionDep, user: UserDep):
    a = _own(session, user, app_id)
    data = body.model_dump(exclude_unset=True)
    new_status = data.pop("status", None)
    if new_status is not None and new_status != a.status:
        if new_status not in TRANSITIONS[a.status]:
            allowed = ", ".join(sorted(TRANSITIONS[a.status])) or "none, this status is final"
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Cannot move from {a.status} to {new_status}. Allowed: {allowed}")
        a.events.append(StatusEvent(from_status=a.status, to_status=new_status))
        a.status = new_status
    for k, v in data.items():
        setattr(a, k, v)
        if k == "url":
            a.link_alive = None
    a.updated_at = now()
    session.commit()
    return _out(a)


@router.delete("/{app_id}", status_code=204, responses={404: {"model": Problem}})
def delete(app_id: int, session: SessionDep, user: UserDep):
    session.delete(_own(session, user, app_id))
    session.commit()

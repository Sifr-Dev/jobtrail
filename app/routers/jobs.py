from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from ..deps import SessionDep, UserDep
from ..models import Job
from ..schemas import JobIn, JobOut, Problem
from ..worker import enqueue

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("", response_model=JobOut, status_code=202, responses={422: {"model": Problem}})
def submit(body: JobIn, session: SessionDep, user: UserDep):
    """Queue background work. The response is 202 with the job; poll GET /jobs/{id}."""
    if body.kind == "csv_import" and not body.csv:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "csv_import needs the csv field")
    payload = {"csv": body.csv} if body.kind == "csv_import" else {"application_ids": body.application_ids}
    return enqueue(session, user.id, body.kind, payload)


@router.get("", response_model=list[JobOut])
def list_(session: SessionDep, user: UserDep):
    return session.scalars(select(Job).where(Job.owner_id == user.id).order_by(Job.id.desc()).limit(50)).all()


@router.get("/{job_id}", response_model=JobOut, responses={404: {"model": Problem}})
def get(job_id: int, session: SessionDep, user: UserDep):
    job = session.scalar(select(Job).where(Job.id == job_id, Job.owner_id == user.id))
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    return job

"""A small database-backed job queue and its worker.

Claiming is a compare-and-set UPDATE, so two workers never run the same job.
A failing job is retried with a growing delay until it runs out of attempts.
"""

from __future__ import annotations

import csv
import io
import json
import threading
import urllib.request
from datetime import timedelta
from typing import Callable

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from .models import Application, Job, StatusEvent, now

Fetcher = Callable[[str], bool]


def default_fetcher(url: str) -> bool:
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "jobtrail-linkcheck/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:  # noqa: S310 - scheme is checked at input
            return 200 <= r.status < 400
    except Exception:
        return False


def enqueue(session, owner_id: int, kind: str, payload: dict) -> Job:
    job = Job(owner_id=owner_id, kind=kind, payload=json.dumps(payload))
    session.add(job)
    session.commit()
    return job


def claim_next(session) -> Job | None:
    candidate = session.scalar(select(Job.id).where(Job.status == "queued", Job.run_at <= now()).order_by(Job.run_at, Job.id).limit(1))
    if candidate is None:
        return None
    res = session.execute(update(Job).where(Job.id == candidate, Job.status == "queued").values(status="running", attempts=Job.attempts + 1))
    session.commit()
    if res.rowcount != 1:  # another worker got it first
        return None
    return session.get(Job, candidate, populate_existing=True)


def _csv_import(session, job: Job, payload: dict) -> dict:
    reader = csv.DictReader(io.StringIO(payload.get("csv", "")))
    need = {"company", "role"}
    if not reader.fieldnames or not need <= {f.strip().lower() for f in reader.fieldnames}:
        raise PermanentError("CSV needs a header row with at least company and role")
    created = skipped = bad = 0
    for row in reader:
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        company, role, url = row.get("company", ""), row.get("role", ""), row.get("url", "")
        if not company or not role or (url and not url.startswith(("http://", "https://"))):
            bad += 1
            continue
        a = Application(owner_id=job.owner_id, company=company[:200], role=role[:200], url=url or None, notes=row.get("notes", "")[:10000])
        a.events.append(StatusEvent(from_status=None, to_status="saved"))
        try:
            with session.begin_nested():
                session.add(a)
        except IntegrityError:
            skipped += 1
            continue
        created += 1
    return {"created": created, "skipped_duplicates": skipped, "rejected_rows": bad}


def _link_check(session, job: Job, payload: dict, fetch: Fetcher) -> dict:
    q = select(Application).where(Application.owner_id == job.owner_id, Application.url.is_not(None))
    ids = payload.get("application_ids")
    if ids:
        q = q.where(Application.id.in_(ids))
    alive = dead = 0
    for a in session.scalars(q):
        a.link_alive = 1 if fetch(a.url) else 0
        alive, dead = alive + (a.link_alive == 1), dead + (a.link_alive == 0)
    return {"alive": alive, "dead": dead}


class PermanentError(Exception):
    """A failure that retrying cannot fix."""


def run_one(session, settings, fetch: Fetcher = default_fetcher) -> bool:
    """Run at most one job. Returns True if a job was claimed."""
    job = claim_next(session)
    if job is None:
        return False
    try:
        payload = json.loads(job.payload)
        if job.kind == "csv_import":
            result = _csv_import(session, job, payload)
        elif job.kind == "link_check":
            result = _link_check(session, job, payload, fetch)
        else:
            raise PermanentError(f"unknown job kind {job.kind}")
        job.status, job.result, job.error, job.finished_at = "done", json.dumps(result), None, now()
    except Exception as exc:  # the worker must survive any job failure
        session.rollback()
        job = session.get(Job, job.id, populate_existing=True)
        job.error = f"{type(exc).__name__}: {exc}"
        if isinstance(exc, PermanentError) or job.attempts >= settings.job_max_attempts:
            job.status, job.finished_at = "failed", now()
        else:
            job.status = "queued"
            job.run_at = now() + timedelta(seconds=settings.job_backoff_seconds * 2 ** (job.attempts - 1))
    session.commit()
    return True


class WorkerThread(threading.Thread):
    def __init__(self, session_factory, settings, fetch: Fetcher = default_fetcher, idle: float = 1.0):
        super().__init__(daemon=True, name="jobtrail-worker")
        self.sf, self.settings, self.fetch, self.idle = session_factory, settings, fetch, idle
        self.stop = threading.Event()

    def run(self) -> None:
        while not self.stop.is_set():
            with self.sf() as s:
                busy = run_one(s, self.settings, self.fetch)
            if not busy:
                self.stop.wait(self.idle)

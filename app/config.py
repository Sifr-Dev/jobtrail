from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///./jobtrail.db"
    secret_key: str = ""
    access_minutes: int = 15
    refresh_days: int = 14
    job_max_attempts: int = 3
    job_backoff_seconds: int = 30
    run_worker: bool = True

    @classmethod
    def from_env(cls) -> "Settings":
        secret = os.environ.get("JOBTRAIL_SECRET_KEY", "")
        if not secret:
            raise RuntimeError("Set JOBTRAIL_SECRET_KEY to a long random string. There is no default on purpose.")
        return cls(
            database_url=os.environ.get("DATABASE_URL", cls.database_url),
            secret_key=secret,
            access_minutes=int(os.environ.get("JOBTRAIL_ACCESS_MINUTES", cls.access_minutes)),
            refresh_days=int(os.environ.get("JOBTRAIL_REFRESH_DAYS", cls.refresh_days)),
            run_worker=os.environ.get("JOBTRAIL_WORKER", "1") != "0",
        )

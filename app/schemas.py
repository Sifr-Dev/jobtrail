from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Status = Literal["saved", "applied", "screening", "interview", "offer", "rejected", "withdrawn"]
JobKind = Literal["csv_import", "link_check"]

# Allowed moves. Terminal states have none.
TRANSITIONS: dict[str, set[str]] = {
    "saved": {"applied", "withdrawn"},
    "applied": {"screening", "interview", "rejected", "withdrawn"},
    "screening": {"interview", "rejected", "withdrawn"},
    "interview": {"offer", "rejected", "withdrawn"},
    "offer": {"rejected", "withdrawn"},
    "rejected": set(),
    "withdrawn": set(),
}


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


class RefreshIn(BaseModel):
    refresh_token: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str


class ApplicationIn(BaseModel):
    company: str = Field(min_length=1, max_length=200)
    role: str = Field(min_length=1, max_length=200)
    url: str | None = Field(default=None, max_length=2000, pattern=r"^https?://")
    notes: str = Field(default="", max_length=10000)

    @field_validator("company", "role")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v


class ApplicationPatch(BaseModel):
    role: str | None = Field(default=None, min_length=1, max_length=200)
    url: str | None = Field(default=None, max_length=2000, pattern=r"^https?://")
    notes: str | None = Field(default=None, max_length=10000)
    status: Status | None = None


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    from_status: str | None
    to_status: str
    at: datetime


class ApplicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    company: str
    role: str
    url: str | None
    status: Status
    notes: str
    link_alive: bool | None
    created_at: datetime
    updated_at: datetime


class ApplicationDetail(ApplicationOut):
    events: list[EventOut]


class Page(BaseModel):
    items: list[ApplicationOut]
    total: int
    limit: int
    offset: int


class JobIn(BaseModel):
    kind: JobKind
    csv: str | None = Field(default=None, max_length=1_000_000, description="CSV text with a header row: company,role,url,notes. For csv_import.")
    application_ids: list[int] | None = Field(default=None, max_length=500, description="Applications to check. For link_check; defaults to all with a url.")


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str
    status: Literal["queued", "running", "done", "failed"]
    attempts: int
    result: str | None
    error: str | None
    created_at: datetime
    finished_at: datetime | None


class Problem(BaseModel):
    detail: str

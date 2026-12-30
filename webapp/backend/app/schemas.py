"""Request bodies (pydantic)."""
from typing import Optional

from pydantic import BaseModel, Field


class ReportIn(BaseModel):
    description: str = Field(min_length=3, max_length=2000)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    accuracyM: Optional[float] = Field(default=None, ge=0, le=5000)  # None if the pin was placed by hand
    category: Optional[str] = None
    siteType: Optional[str] = None
    area: Optional[str] = None
    lang: Optional[str] = None          # UI language; the engine detects the text's own language


class LoginIn(BaseModel):
    username: str
    password: str


class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=6, max_length=128)
    fullName: str = ""


class UserIn(RegisterIn):
    role: str = Field(pattern="^(citizen|phi|admin)$")


class NoteIn(BaseModel):
    note: str = Field(default="", max_length=2000)


class StatusIn(NoteIn):
    status: str

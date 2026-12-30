"""
Database tables (PostgreSQL + PostGIS).

  users          citizen / phi / admin accounts
  incidents      one breeding site = one cluster of module (g); status follows the PHI's work
  reports        citizen reports; geom is a PostGIS geography point; engine decision + explanation saved
  reviews        deferred pairs (Possible Duplicate): report vs candidate incident, waiting for a PHI
  review_actions log of every PHI / admin action (NFR-06)
"""
from datetime import datetime, timezone

from geoalchemy2 import Geography
from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

STATUSES = ("Submitted", "Being checked", "Site inspected", "Cleared")
ROLES = ("citizen", "phi", "admin")


def now():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    fullName: Mapped[str] = mapped_column(String(128), default="")
    role: Mapped[str] = mapped_column(String(16))
    passwordHash: Mapped[str] = mapped_column(String(256))
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Incident(Base):
    __tablename__ = "incidents"
    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(String(32), default="Submitted", index=True)
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updatedAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    closedAt: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reports: Mapped[list["Report"]] = relationship(back_populates="incident", foreign_keys="Report.incidentId")


class Report(Base):
    __tablename__ = "reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    trackingCode: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    externalId: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)  # e.g. R00001 (dummy)
    source: Mapped[str] = mapped_column(String(16), default="web")
    citizenId: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    description: Mapped[str] = mapped_column(Text, default="")
    lang: Mapped[str] = mapped_column(String(8), default="")
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    geom = mapped_column(Geography(geometry_type="POINT", srid=4326, spatial_index=True), nullable=True)
    geohash7: Mapped[str | None] = mapped_column(String(12), nullable=True, index=True)
    accuracyM: Mapped[float | None] = mapped_column(Float, nullable=True)
    reportedAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    siteType: Mapped[str | None] = mapped_column(String(64), nullable=True)
    area: Mapped[str | None] = mapped_column(String(64), nullable=True)
    incidentId: Mapped[int | None] = mapped_column(ForeignKey("incidents.id"), nullable=True, index=True)
    incident: Mapped[Incident | None] = relationship(back_populates="reports", foreign_keys=[incidentId])
    # engine output (module (g) decision for this report on arrival)
    decision: Mapped[str | None] = mapped_column(String(32), nullable=True)
    decisionReason: Mapped[str] = mapped_column(Text, default="")
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    coverage: Mapped[float | None] = mapped_column(Float, nullable=True)
    linkFraction: Mapped[float | None] = mapped_column(Float, nullable=True)
    candidateIncidentId: Mapped[int | None] = mapped_column(Integer, nullable=True)
    matchedReportId: Mapped[int | None] = mapped_column(Integer, nullable=True)  # medoid it was compared with
    comparisons: Mapped[int] = mapped_column(Integer, default=0)
    engineMs: Mapped[float | None] = mapped_column(Float, nullable=True)
    explanation = mapped_column(JSON().with_variant(JSONB, "postgresql"), nullable=True)
    phiDecision: Mapped[str | None] = mapped_column(String(32), nullable=True)  # confirmed / rejected / detached
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Review(Base):
    __tablename__ = "reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    reportId: Mapped[int] = mapped_column(ForeignKey("reports.id"), index=True)
    candidateIncidentId: Mapped[int] = mapped_column(Integer, index=True)
    matchedReportId: Mapped[int | None] = mapped_column(Integer, nullable=True)
    score: Mapped[float] = mapped_column(Float)
    coverage: Mapped[float] = mapped_column(Float)
    linkFraction: Mapped[float] = mapped_column(Float)
    kind: Mapped[str] = mapped_column(String(32))     # insufficient evidence / review band / anti-chaining
    reason: Mapped[str] = mapped_column(Text, default="")
    state: Mapped[str] = mapped_column(String(16), default="pending", index=True)  # pending/confirmed/rejected
    createdAt: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    decidedAt: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decidedBy: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")


class ReviewAction(Base):
    __tablename__ = "review_actions"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    userId: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    username: Mapped[str] = mapped_column(String(64), default="")
    action: Mapped[str] = mapped_column(String(32))
    reportId: Mapped[int | None] = mapped_column(Integer, nullable=True)
    incidentId: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reviewId: Mapped[int | None] = mapped_column(Integer, nullable=True)
    detail: Mapped[str] = mapped_column(Text, default="")

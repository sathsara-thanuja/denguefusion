"""Citizen side: vocab lists, submit a report (runs the duplicate check), track status, login / register."""
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from geoalchemy2 import WKTElement
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import vocab
from app.db import getDb
from app.engineService import service
from app.models import STATUSES, Incident, Report, Review, User
from app.schemas import LoginIn, RegisterIn, ReportIn
from app.security import checkPassword, hashPassword, makeToken, optionalUser, requireRole
from app.serialize import userOut

router = APIRouter(prefix="/api")
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def newCode(db):
    while True:
        code = "DF-" + "".join(secrets.choice(ALPHABET) for _ in range(6))
        if not db.scalar(select(Report.id).where(Report.trackingCode == code)):
            return code


@router.get("/vocab")
def getVocab():
    return {"categories": vocab.CATEGORIES, "siteTypes": vocab.SITE_TYPES, "areas": vocab.AREAS,
            "statuses": list(STATUSES)}


def saveReport(db: Session, body: ReportIn, citizen=None, reportedAt=None, source="web", externalId=None):
    """Insert a report and run the engine's duplicate check (module (g)). Caller commits."""
    for name, allowed in (("category", vocab.CATEGORIES), ("siteType", vocab.SITE_TYPES), ("area", vocab.AREAS)):
        v = getattr(body, name)
        if v is not None and v != "" and v not in allowed:
            raise HTTPException(422, f"unknown {name} {v!r}")
    eng = service()
    row = Report(trackingCode=newCode(db), externalId=externalId, source=source,
                 citizenId=citizen.id if citizen else None, description=body.description.strip(),
                 lang=eng.detectLanguage(body.description), lat=body.lat, lon=body.lon,
                 geom=WKTElement(f"POINT({body.lon} {body.lat})", srid=4326), accuracyM=body.accuracyM,
                 reportedAt=reportedAt or datetime.now(timezone.utc), category=body.category or None,
                 siteType=body.siteType or None, area=body.area or None)
    db.add(row)
    db.flush()
    _, review = eng.checkDuplicate(db, row)
    return row, review


@router.post("/reports")
def submitReport(body: ReportIn, db: Session = Depends(getDb), user=Depends(optionalUser)):
    row, review = saveReport(db, body, citizen=user if user and user.role == "citizen" else None)
    db.commit()
    return {"trackingCode": row.trackingCode, "status": "Submitted",
            "linkedToExisting": row.decision == "Duplicate", "underReview": review is not None,
            "engineMs": row.engineMs}


def trackOut(db, row):
    inc = db.get(Incident, row.incidentId) if row.incidentId else None
    status = inc.status if inc else "Submitted"
    pending = db.scalar(select(func.count(Review.id)).where(Review.reportId == row.id, Review.state == "pending"))
    if status == "Submitted" and pending:
        status = "Being checked"
    others = db.scalar(select(func.count(Report.id)).where(Report.incidentId == row.incidentId)) if inc else 1
    return {"trackingCode": row.trackingCode, "description": row.description,
            "reportedAt": row.reportedAt.isoformat(), "status": status, "step": STATUSES.index(status),
            "steps": list(STATUSES), "reportsAtSameSite": others,
            "updatedAt": inc.updatedAt.isoformat() if inc and inc.updatedAt else None}


@router.get("/reports/track/{code}")
def track(code: str, db: Session = Depends(getDb)):
    row = db.scalar(select(Report).where(Report.trackingCode == code.strip().upper()))
    if row is None:
        raise HTTPException(404, "no report with this tracking code")
    return trackOut(db, row)


@router.get("/my/reports")
def myReports(db: Session = Depends(getDb), user=Depends(requireRole("citizen"))):
    rows = db.scalars(select(Report).where(Report.citizenId == user.id).order_by(Report.reportedAt.desc())).all()
    return [trackOut(db, r) for r in rows]


@router.post("/auth/login")
def login(body: LoginIn, db: Session = Depends(getDb)):
    u = db.scalar(select(User).where(User.username == body.username.strip()))
    if u is None or not checkPassword(body.password, u.passwordHash):
        raise HTTPException(401, "wrong username or password")
    return {"token": makeToken(u), "user": userOut(u)}


@router.post("/auth/register")
def register(body: RegisterIn, db: Session = Depends(getDb)):
    if db.scalar(select(User.id).where(User.username == body.username)):
        raise HTTPException(409, "username taken")
    u = User(username=body.username, fullName=body.fullName, role="citizen", passwordHash=hashPassword(body.password))
    db.add(u)
    db.commit()
    return {"token": makeToken(u), "user": userOut(u)}


@router.get("/auth/me")
def me(user=Depends(optionalUser)):
    if user is None:
        raise HTTPException(401, "not logged in")
    return userOut(user)

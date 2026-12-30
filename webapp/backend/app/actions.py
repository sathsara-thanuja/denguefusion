"""PHI actions that change incidents: confirm / reject a deferred pair, merge, detach, status. All logged."""
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import STATUSES, Incident, Report, Review, ReviewAction


def now():
    return datetime.now(timezone.utc)


def log(db: Session, user, action, reportId=None, incidentId=None, reviewId=None, detail=""):
    db.add(ReviewAction(userId=user.id if user else None, username=user.username if user else "system",
                        action=action, reportId=reportId, incidentId=incidentId, reviewId=reviewId, detail=detail))


def mergeIncidents(db: Session, fromId, intoId):
    """Move every report of incident fromId into intoId and delete fromId. Reviews follow."""
    if fromId == intoId:
        return
    db.execute(update(Report).where(Report.incidentId == fromId).values(incidentId=intoId))
    db.execute(update(Review).where(Review.candidateIncidentId == fromId).values(candidateIncidentId=intoId))
    db.execute(update(Report).where(Report.candidateIncidentId == fromId).values(candidateIncidentId=intoId))
    db.flush()
    inc = db.get(Incident, fromId)
    if inc is not None:
        db.delete(inc)
    target = db.get(Incident, intoId)
    target.updatedAt = now()
    # pending reviews that now point a report at its own incident are moot
    for rv in db.scalars(select(Review).join(Report, Report.id == Review.reportId)
                         .where(Review.state == "pending", Review.candidateIncidentId == intoId,
                                Report.incidentId == intoId)):
        rv.state, rv.decidedAt, rv.note = "merged", now(), "report already in this incident"


def pendingReview(db, reviewId):
    rv = db.get(Review, reviewId)
    if rv is None:
        raise HTTPException(404, "review not found")
    if rv.state != "pending":
        raise HTTPException(409, f"review already {rv.state}")
    return rv


def confirm(db: Session, user, reviewId, note=""):
    rv = pendingReview(db, reviewId)
    rep = db.get(Report, rv.reportId)
    if db.get(Incident, rv.candidateIncidentId) is None:
        raise HTTPException(409, "candidate incident no longer exists")
    fromId = rep.incidentId
    rv.state, rv.decidedAt, rv.decidedBy, rv.note = "confirmed", now(), user.id, note
    rep.phiDecision = "confirmed"
    mergeIncidents(db, fromId, rv.candidateIncidentId)
    log(db, user, "confirm duplicate", rep.id, rv.candidateIncidentId, rv.id,
        f"merged incident {fromId} into {rv.candidateIncidentId}. {note}".strip())


def reject(db: Session, user, reviewId, note=""):
    rv = pendingReview(db, reviewId)
    rep = db.get(Report, rv.reportId)
    rv.state, rv.decidedAt, rv.decidedBy, rv.note = "rejected", now(), user.id, note
    rep.phiDecision = "rejected"
    log(db, user, "reject (not duplicate)", rep.id, rep.incidentId, rv.id,
        f"kept apart from incident {rv.candidateIncidentId}. {note}".strip())


def detach(db: Session, user, reportId, note=""):
    rep = db.get(Report, reportId)
    if rep is None:
        raise HTTPException(404, "report not found")
    old = rep.incidentId
    n = len(db.scalars(select(Report.id).where(Report.incidentId == old)).all())
    if n <= 1:
        raise HTTPException(409, "report is already alone in its incident")
    inc = Incident(status="Submitted")
    db.add(inc)
    db.flush()
    rep.incidentId, rep.phiDecision = inc.id, "detached"
    log(db, user, "detach report", rep.id, inc.id, None, f"moved out of incident {old}. {note}".strip())
    return inc


def setStatus(db: Session, user, incidentId, status, note=""):
    if status not in STATUSES:
        raise HTTPException(422, f"status must be one of {STATUSES}")
    inc = db.get(Incident, incidentId)
    if inc is None:
        raise HTTPException(404, "incident not found")
    old = inc.status
    inc.status, inc.updatedAt = status, now()
    inc.closedAt = now() if status == "Cleared" else None
    log(db, user, "close as cleared" if status == "Cleared" else "set status", None, inc.id, None,
        f"{old} -> {status}. {note}".strip())
    return inc

"""PHI side: review queue of deferred pairs, side-by-side review, incidents, map, log, dashboard; admin users."""
import statistics

from fastapi import APIRouter, Depends, HTTPException, Query
from geoalchemy2 import Geography, Geometry
from sqlalchemy import cast, func, select
from sqlalchemy.orm import Session

from app import actions
from app.db import getDb
from app.engineService import service
from app.models import STATUSES, Incident, Report, Review, ReviewAction, User
from app.schemas import NoteIn, StatusIn, UserIn
from app.security import hashPassword, requireAdmin, requirePhi
from app.serialize import incidentOut, reportOut, reviewOut, userOut

router = APIRouter(prefix="/api")


def incidentCounts(db, ids):
    if not ids:
        return {}
    return dict(db.execute(select(Report.incidentId, func.count(Report.id))
                           .where(Report.incidentId.in_(ids)).group_by(Report.incidentId)).all())


# ---------------------------------------------------------------- review queue
@router.get("/phi/queue")
def queue(state: str = "pending", kind: str | None = None, limit: int = Query(200, le=1000),
          db: Session = Depends(getDb), user=Depends(requirePhi)):
    q = select(Review, Report).join(Report, Report.id == Review.reportId).where(Review.state == state)
    if kind:
        q = q.where(Review.kind == kind)
    q = q.order_by(Review.score.desc(), Review.coverage.desc(), Review.id).limit(limit)
    rows = db.execute(q).all()
    counts = incidentCounts(db, list({v.candidateIncidentId for v, _ in rows}))
    out = []
    for v, r in rows:
        d = reviewOut(v)
        d.update(description=r.description, lang=r.lang, area=r.area, reportedAt=r.reportedAt.isoformat(),
                 candidateSize=counts.get(v.candidateIncidentId, 0))
        out.append(d)
    return out


@router.get("/phi/reviews/{reviewId}")
def reviewDetail(reviewId: int, db: Session = Depends(getDb), user=Depends(requirePhi)):
    v = db.get(Review, reviewId)
    if v is None:
        raise HTTPException(404, "review not found")
    rep = db.get(Report, v.reportId)
    matched = db.get(Report, v.matchedReportId) if v.matchedReportId else None
    inc = db.get(Incident, v.candidateIncidentId)
    members = db.scalars(select(Report).where(Report.incidentId == v.candidateIncidentId)
                         .order_by(Report.reportedAt)).all() if inc else []
    links = {l["reportId"]: l["S"] for l in (rep.explanation or {}).get("links", [])}
    dist = None
    if matched is not None and rep.geom is not None and matched.geom is not None:
        dist = db.scalar(select(func.ST_Distance(Report.geom, select(Report.geom).where(Report.id == matched.id)
                                                 .scalar_subquery())).where(Report.id == rep.id))
    return {"review": reviewOut(v), "report": reportOut(rep, full=True),
            "matched": reportOut(matched) if matched else None,
            "incident": incidentOut(inc, len(members)) if inc else None,
            "members": [dict(reportOut(m), S=links.get(m.id)) for m in members],
            "distanceM": round(dist, 1) if dist is not None else None, "engine": service().info()}


@router.post("/phi/reviews/{reviewId}/confirm")
def confirmReview(reviewId: int, body: NoteIn, db: Session = Depends(getDb), user=Depends(requirePhi)):
    actions.confirm(db, user, reviewId, body.note)
    db.commit()
    return {"ok": True}


@router.post("/phi/reviews/{reviewId}/reject")
def rejectReview(reviewId: int, body: NoteIn, db: Session = Depends(getDb), user=Depends(requirePhi)):
    actions.reject(db, user, reviewId, body.note)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- reports and incidents
@router.get("/phi/reports/{reportId}")
def reportDetail(reportId: int, db: Session = Depends(getDb), user=Depends(requirePhi)):
    r = db.get(Report, reportId)
    if r is None:
        raise HTTPException(404, "report not found")
    return reportOut(r, full=True)


@router.get("/phi/reports/{reportId}/nearby")
def nearby(reportId: int, radiusM: float = Query(200, le=5000), db: Session = Depends(getDb),
           user=Depends(requirePhi)):
    r = db.get(Report, reportId)
    if r is None or r.geom is None:
        raise HTTPException(404, "report not found or has no location")
    d = func.ST_Distance(Report.geom, r.geom)
    rows = db.execute(select(Report, d).where(Report.id != r.id, func.ST_DWithin(Report.geom, r.geom, radiusM))
                      .order_by(d).limit(100)).all()
    return [dict(reportOut(x), distanceM=round(dist, 1)) for x, dist in rows]


@router.post("/phi/reports/{reportId}/detach")
def detachReport(reportId: int, body: NoteIn, db: Session = Depends(getDb), user=Depends(requirePhi)):
    inc = actions.detach(db, user, reportId, body.note)
    db.commit()
    return {"ok": True, "newIncidentId": inc.id}


@router.get("/phi/incidents")
def incidents(status: str | None = None, limit: int = Query(200, le=2000), db: Session = Depends(getDb),
              user=Depends(requirePhi)):
    q = select(Incident, func.count(Report.id).label("n")).join(Report, Report.incidentId == Incident.id) \
        .group_by(Incident.id).order_by(Incident.updatedAt.desc()).limit(limit)
    if status:
        q = q.where(Incident.status == status)
    return [incidentOut(i, n) for i, n in db.execute(q).all()]


@router.get("/phi/incidents/{incidentId}")
def incidentDetail(incidentId: int, db: Session = Depends(getDb), user=Depends(requirePhi)):
    inc = db.get(Incident, incidentId)
    if inc is None:
        raise HTTPException(404, "incident not found (it may have been merged)")
    members = db.scalars(select(Report).where(Report.incidentId == incidentId).order_by(Report.reportedAt)).all()
    ids = [m.id for m in members]
    pend = db.scalars(select(Review).where(Review.state == "pending",
                                           (Review.candidateIncidentId == incidentId) | Review.reportId.in_(ids))).all()
    acts = db.scalars(select(ReviewAction).where(ReviewAction.incidentId == incidentId)
                      .order_by(ReviewAction.at.desc()).limit(50)).all()
    return {"incident": incidentOut(inc, len(members)), "members": [reportOut(m) for m in members],
            "pendingReviews": [reviewOut(v) for v in pend], "log": [logOut(a) for a in acts]}


@router.post("/phi/incidents/{incidentId}/status")
def incidentStatus(incidentId: int, body: StatusIn, db: Session = Depends(getDb), user=Depends(requirePhi)):
    inc = actions.setStatus(db, user, incidentId, body.status, body.note)
    db.commit()
    return incidentOut(inc)


# ---------------------------------------------------------------- map (PostGIS)
@router.get("/map/incidents")
def mapIncidents(bbox: str | None = None, status: str | None = None, db: Session = Depends(getDb),
                 user=Depends(requirePhi)):
    """One marker per incident: centroid of its reports (ST_Centroid of ST_Collect). bbox = minLon,minLat,maxLon,maxLat."""
    g = cast(Report.geom, Geometry)
    centroid = func.ST_Centroid(func.ST_Collect(g))
    pendingQ = select(func.count(Review.id)).where(Review.state == "pending",
                                                   Review.candidateIncidentId == Incident.id).scalar_subquery()
    q = (select(Incident.id, Incident.status, func.count(Report.id), func.ST_Y(centroid), func.ST_X(centroid),
                func.max(Report.reportedAt), func.min(Report.reportedAt), pendingQ)
         .join(Report, Report.incidentId == Incident.id).where(Report.geom.is_not(None)).group_by(Incident.id))
    if status:
        q = q.where(Incident.status == status)
    if bbox:
        try:
            x1, y1, x2, y2 = (float(v) for v in bbox.split(","))
        except ValueError:
            raise HTTPException(422, "bbox must be minLon,minLat,maxLon,maxLat")
        q = q.where(func.ST_Intersects(Report.geom, cast(func.ST_MakeEnvelope(x1, y1, x2, y2, 4326), Geography)))
    rows = db.execute(q.limit(5000)).all()
    return [{"id": i, "status": s, "reportCount": n, "lat": lat, "lon": lon, "lastReportAt": last.isoformat(),
             "firstReportAt": first.isoformat(), "pendingReviews": p} for i, s, n, lat, lon, last, first, p in rows]


# ---------------------------------------------------------------- log and dashboard
def logOut(a):
    return {"id": a.id, "at": a.at.isoformat(), "username": a.username, "action": a.action,
            "reportId": a.reportId, "incidentId": a.incidentId, "reviewId": a.reviewId, "detail": a.detail}


@router.get("/phi/log")
def actionLog(limit: int = Query(200, le=2000), db: Session = Depends(getDb), user=Depends(requirePhi)):
    return [logOut(a) for a in db.scalars(select(ReviewAction).order_by(ReviewAction.at.desc()).limit(limit))]


@router.get("/phi/stats")
def stats(db: Session = Depends(getDb), user=Depends(requirePhi)):
    dec = dict(db.execute(select(Report.decision, func.count(Report.id)).group_by(Report.decision)).all())
    rev = dict(db.execute(select(Review.state, func.count(Review.id)).group_by(Review.state)).all())
    kinds = dict(db.execute(select(Review.kind, func.count(Review.id)).where(Review.state == "pending")
                            .group_by(Review.kind)).all())
    st = dict(db.execute(select(Incident.status, func.count(Incident.id)).group_by(Incident.status)).all())
    ms = [m for m in db.scalars(select(Report.engineMs).where(Report.engineMs.is_not(None))
                                .order_by(Report.id.desc()).limit(2000))]
    p95 = sorted(ms)[int(0.95 * (len(ms) - 1))] if ms else None
    nRep = sum(dec.values())
    return {"reports": nRep, "incidents": sum(st.values()), "incidentsByStatus": {s: st.get(s, 0) for s in STATUSES},
            "decisions": {k or "none": v for k, v in dec.items()}, "reviews": rev, "pendingByKind": kinds,
            "inspectionsAvoided": nRep - sum(st.values()),
            "engineMs": {"mean": round(statistics.mean(ms), 2) if ms else None,
                         "p95": round(p95, 2) if p95 is not None else None, "max": round(max(ms), 2) if ms else None,
                         "n": len(ms), "under2s": sum(1 for m in ms if m < 2000)},
            "engine": service().info()}


# ---------------------------------------------------------------- admin
@router.get("/admin/users")
def listUsers(db: Session = Depends(getDb), user=Depends(requireAdmin)):
    return [userOut(u) for u in db.scalars(select(User).order_by(User.id))]


@router.post("/admin/users")
def createUser(body: UserIn, db: Session = Depends(getDb), user=Depends(requireAdmin)):
    if db.scalar(select(User.id).where(User.username == body.username)):
        raise HTTPException(409, "username taken")
    u = User(username=body.username, fullName=body.fullName, role=body.role, passwordHash=hashPassword(body.password))
    db.add(u)
    db.flush()
    actions.log(db, user, "create user", detail=f"{u.username} ({u.role})")
    db.commit()
    return userOut(u)

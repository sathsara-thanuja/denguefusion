"""DB rows -> JSON for the screens."""
from app.models import STATUSES


def reportOut(r, full=False):
    d = {"id": r.id, "trackingCode": r.trackingCode, "externalId": r.externalId, "source": r.source,
         "description": r.description, "lang": r.lang, "lat": r.lat, "lon": r.lon, "accuracyM": r.accuracyM,
         "reportedAt": r.reportedAt.isoformat() if r.reportedAt else None, "category": r.category,
         "siteType": r.siteType, "area": r.area, "incidentId": r.incidentId, "decision": r.decision,
         "decisionReason": r.decisionReason, "score": r.score, "coverage": r.coverage,
         "linkFraction": r.linkFraction, "candidateIncidentId": r.candidateIncidentId,
         "matchedReportId": r.matchedReportId, "comparisons": r.comparisons, "engineMs": r.engineMs,
         "phiDecision": r.phiDecision}
    if full:
        d["explanation"] = r.explanation
    return d


def incidentOut(i, count=None):
    return {"id": i.id, "status": i.status, "statusStep": STATUSES.index(i.status) if i.status in STATUSES else 0,
            "createdAt": i.createdAt.isoformat() if i.createdAt else None,
            "updatedAt": i.updatedAt.isoformat() if i.updatedAt else None,
            "closedAt": i.closedAt.isoformat() if i.closedAt else None, "reportCount": count}


def reviewOut(v):
    return {"id": v.id, "reportId": v.reportId, "candidateIncidentId": v.candidateIncidentId,
            "matchedReportId": v.matchedReportId, "score": v.score, "coverage": v.coverage,
            "linkFraction": v.linkFraction, "kind": v.kind, "reason": v.reason, "state": v.state,
            "createdAt": v.createdAt.isoformat() if v.createdAt else None,
            "decidedAt": v.decidedAt.isoformat() if v.decidedAt else None, "note": v.note}


def userOut(u):
    return {"id": u.id, "username": u.username, "fullName": u.fullName, "role": u.role}

"""
The only place the web app touches the G-MSTEF engine package (engine/ in the repo root).

At start-up:
  - config/frozenParams.json -> method P (or DF_METHOD) entry -> engine.config.buildEngine
  - CCN IDFs fitted on the TRAIN split (same as tuning / final test), lexicon/bsclV1.csv
For each new report (checkDuplicate):
  1. Load from the DB every incident that has a member in the report's geohash-7 cell or one of
     its 8 neighbours (the blocking cells of module (g)); load all members of those incidents.
  2. Rebuild an engine ClusterStore with just those clusters (members in arrival order, so medoids
     are what the engine itself would compute) and call store.process(report): the engine's own
     Algorithm 1 decides (blocking window, medoid score, link fraction, theta_low / theta_high,
     E_min, phi). Nothing about the decision is re-implemented here.
  3. Map the engine's cluster back to a DB incident. Deferred reports (Possible Duplicate) start
     their own incident, exactly as the engine does without a resolver, and a Review row is made
     for the PHI; the PHI's confirm then merges, reject keeps them apart.
A lock makes checks run one at a time (a single server process), so two reports cannot race.
"""
import json
import math
import sys
import threading
import time
from dataclasses import asdict, is_dataclass
from datetime import date, datetime, timedelta, timezone

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Incident, Report, Review
from app.settings import settings

SL_TZ = timezone(timedelta(hours=5, minutes=30))   # Sri Lanka time, as the engine expects

if str(settings.dfRoot) not in sys.path:
    sys.path.insert(0, str(settings.dfRoot))
try:
    import engine as gmstef                                   # noqa: E402
    from engine.cluster import Cluster, ClusterStore          # noqa: E402
    from engine.config import buildEngine, loadConfig         # noqa: E402
    from engine.decision import DUPLICATE, NON_DUPLICATE, POSSIBLE  # noqa: E402
    from engine.geohash import encode, neighbours             # noqa: E402
    from engine.lexicon import Lexicon                        # noqa: E402
    from engine.preprocess import detectLanguage, makeReport  # noqa: E402
except ImportError as e:
    raise SystemExit(f"Cannot import the engine package from {settings.dfRoot} ({e}). "
                     "Set DF_ROOT in .env to the repo root that holds engine\\.")

GEOHASH_PRECISION = 7


def toSl(dt):
    """aware datetime -> naive Sri Lanka time (engine convention)."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt
    return dt.astimezone(SL_TZ).replace(tzinfo=None)


def jsonable(x):
    """Engine objects (dataclasses, frozensets, datetimes, numpy numbers) -> plain JSON values."""
    if is_dataclass(x):
        return jsonable(asdict(x))
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, set, frozenset)):
        items = [jsonable(v) for v in x]
        return sorted(items, key=str) if isinstance(x, (set, frozenset)) else items
    if isinstance(x, (datetime, date)):
        return x.isoformat()
    if isinstance(x, bool) or x is None or isinstance(x, str):
        return x
    if isinstance(x, (int, float)):
        return None if isinstance(x, float) and (math.isnan(x) or math.isinf(x)) else x
    if hasattr(x, "item"):
        return jsonable(x.item())
    return str(x)


def explain(result, cfg):
    """Explanation saved with the decision: S, E, gates, per-feature score / mask / weight / contribution."""
    if result is None:
        return None
    ev = result.evidence or {}
    features = {}
    for k in ("T", "G", "M", "C"):
        e = ev.get(k)
        features[k] = {"score": round(e.score, 4) if e else 0.0, "mask": e.mask if e else 0,
                       "baseWeight": cfg["weights"][k], "weightUsed": round(result.weights.get(k, 0.0), 4),
                       "contribution": round(result.contributions.get(k, 0.0), 4),
                       "details": jsonable(e.details) if e else {"reason": "module not used"}}
    return {"S": round(result.score, 4), "E": round(result.coverage, 4), "base": round(result.base, 4),
            "gates": jsonable(result.gates), "triggered": list(result.triggered), "missing": list(result.missing),
            "features": features}


def trainReports(path):
    """Unique reports of the train pairs file (same columns as experiments/runEngine.reportsOf)."""
    pairs = pd.read_csv(path, encoding="utf-8-sig")
    out = {}
    for s in ("a", "b"):
        for row in pairs.to_dict("records"):
            rid = row[f"report_id_{s}"]
            if rid in out:
                continue
            when = row.get(f"reported_at_{s}")
            out[rid] = makeReport(rid, row[f"description_{s}"], lang=row.get(f"language_{s}"),
                                  lat=row.get(f"lat_{s}"), lon=row.get(f"lon_{s}"),
                                  reportedAt=pd.to_datetime(when).to_pydatetime() if isinstance(when, str) else None)
    return list(out.values())


class EngineService:
    def __init__(self):
        for p in (settings.configPath, settings.lexiconPath, settings.trainPath):
            if not p.exists():
                raise SystemExit(f"Missing {p}. The web app needs the frozen engine files (see README).")
        self.frozen = loadConfig(settings.configPath)
        if self.frozen.get("tunedOn") != "val":
            print("WARNING: frozenParams.json is not marked tunedOn = val")
        if settings.method not in self.frozen["methods"]:
            raise SystemExit(f"method {settings.method} not in frozenParams.json")
        self.cfg = self.frozen["methods"][settings.method]
        self.lexicon = Lexicon.load(str(settings.lexiconPath))
        t0 = time.perf_counter()
        self.gm = buildEngine(self.cfg, self.lexicon, trainReports(settings.trainPath))
        self.fitSeconds = time.perf_counter() - t0
        self.lock = threading.Lock()

    # ---- info for the dashboard ---------------------------------------------------------
    def info(self):
        c = self.cfg
        return {"engineVersion": gmstef.__version__, "frozenAt": self.frozen.get("frozen"),
                "frozenEngineVersion": self.frozen.get("engineVersion"), "tunedOn": self.frozen.get("tunedOn"),
                "method": settings.method, "weights": c["weights"], "thetaLow": c["thetaLow"],
                "thetaHigh": c["thetaHigh"], "eMin": c["eMin"], "phi": c.get("phi", 0.5),
                "lambdaDays": c["lambdaDays"], "kappa": c["kappa"], "rho": c["rho"], "gates": c["gates"],
                "lexicon": self.lexicon.version if hasattr(self.lexicon, "version") else "",
                "fitSeconds": round(self.fitSeconds, 2)}

    def detectLanguage(self, text):
        return detectLanguage(text)

    # ---- DB row <-> engine Report -------------------------------------------------------
    def toEngine(self, row: Report, incident: Incident | None):
        status = incident.status if incident is not None else None
        closed = toSl(incident.closedAt) if incident is not None else None
        return makeReport(str(row.id), row.description, lang=row.lang or None, lat=row.lat, lon=row.lon,
                          accuracyM=row.accuracyM, reportedAt=toSl(row.reportedAt), status=status,
                          closedAt=closed,
                          structured={"category": row.category, "siteType": row.siteType, "area": row.area})

    def _store(self):
        c = self.cfg
        return ClusterStore(self.gm.compare, c["thetaLow"], c["thetaHigh"], eMin=c["eMin"],
                            phi=c.get("phi", 0.5), lam=c["lambdaDays"], precision=GEOHASH_PRECISION,
                            blocking=True)

    def _loadCandidates(self, db: Session, row: Report):
        if row.geohash7 is None:
            return []
        cells = sorted(neighbours(row.geohash7))
        ids = db.scalars(select(Report.incidentId).where(Report.geohash7.in_(cells), Report.id != row.id,
                                                         Report.incidentId.is_not(None)).distinct()).all()
        if not ids:
            return []
        incs = {i.id: i for i in db.scalars(select(Incident).where(Incident.id.in_(ids)))}
        members = db.scalars(select(Report).where(Report.incidentId.in_(ids), Report.id != row.id)
                             .order_by(Report.reportedAt, Report.id)).all()
        byInc = {}
        for m in members:
            byInc.setdefault(m.incidentId, []).append(m)
        return [(incs[i], byInc[i]) for i in sorted(byInc)]

    # ---- main call ------------------------------------------------------------------------
    def checkDuplicate(self, db: Session, row: Report):
        """Run module (g) for a saved report row (incidentId still None). Commits nothing; caller commits."""
        if row.lat is not None and row.lon is not None:
            row.geohash7 = encode(row.lat, row.lon, GEOHASH_PRECISION)
        with self.lock:
            t0 = time.perf_counter()
            store = self._store()
            local2db = {}
            for idx, (inc, members) in enumerate(self._loadCandidates(db, row)):
                store.clusters[idx] = Cluster(idx)
                local2db[idx] = inc.id
                for m in members:
                    store.addTo(self.toEngine(m, inc), idx)
            r = self.toEngine(row, None)
            tProcess = time.perf_counter()
            a = store.process(r)
            t1 = time.perf_counter()

        matched = None
        if a.result is not None:
            for k, v in store.cache.items():
                if v is a.result and r.reportId in k:
                    other = k[0] if k[1] == r.reportId else k[1]
                    matched = int(other)
                    break
        candidateDb = local2db.get(a.candidateId) if a.candidateId is not None else None

        if a.clusterId in local2db:                    # joined an existing incident (Duplicate)
            incident = db.get(Incident, local2db[a.clusterId])
            incident.updatedAt = datetime.now(timezone.utc)
        else:                                          # new incident (Non-Duplicate, or deferred)
            incident = Incident(status="Submitted")
            db.add(incident)
            db.flush()
        row.incidentId = incident.id
        row.decision, row.decisionReason = a.decision, a.reason
        row.score, row.coverage, row.linkFraction = a.score, a.coverage, a.linkFraction
        row.candidateIncidentId, row.matchedReportId = candidateDb, matched
        row.comparisons = a.comparisons
        row.engineMs = round(1000 * (t1 - t0), 3)
        exp = explain(a.result, self.cfg) or {}
        if a.candidateId is not None:
            K = store.clusters[a.candidateId]
            exp["links"] = [{"reportId": int(q.reportId), "S": round(store.score(r, q).score, 4)}
                            for q in K.members if q.reportId != r.reportId]
        exp.update({"decision": a.decision, "reason": a.reason, "candidates": a.candidates,
                    "comparisons": a.comparisons, "linkFraction": round(a.linkFraction, 4),
                    "processMs": round(1000 * (t1 - tProcess), 3), "totalMs": row.engineMs,
                    "method": settings.method, "thetaLow": self.cfg["thetaLow"], "thetaHigh": self.cfg["thetaHigh"],
                    "eMin": self.cfg["eMin"], "phi": self.cfg.get("phi", 0.5)})
        row.explanation = json.loads(json.dumps(exp))

        review = None
        if a.decision == POSSIBLE and candidateDb is not None:
            if a.coverage < self.cfg["eMin"]:
                kind = "insufficient evidence"
            elif a.score >= self.cfg["thetaHigh"]:
                kind = "anti-chaining"
            else:
                kind = "review band"
            review = Review(reportId=row.id, candidateIncidentId=candidateDb, matchedReportId=matched,
                            score=a.score, coverage=a.coverage, linkFraction=a.linkFraction, kind=kind,
                            reason=a.reason)
            db.add(review)
        return a, review


_service = None


def service():
    global _service
    if _service is None:
        _service = EngineService()
    return _service


__all__ = ["service", "SL_TZ", "toSl", "DUPLICATE", "POSSIBLE", "NON_DUPLICATE"]

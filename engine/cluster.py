"""
(g) Incident-cluster resolution and blocking (Section 3.4.6 (g), Algorithm 1).

For a new report r:
  1. Block: candidate clusters have a member in the geohash cell of r (precision 7, about 150 m)
     or one of its 8 neighbours, reported within 3 * lambda days of r.
  2. For each candidate cluster K: S(r, medoid(K)) and the link fraction
        f_K = |{q in K : S(r, q) >= theta_low}| / |K|
     Keep the cluster with the highest S(r, medoid).
  3. Decide (lines 12-16 of Algorithm 1):
        no candidate                          -> Non-Duplicate, new cluster
        E(best) < E_min                       -> Possible Duplicate (insufficient evidence)
        S >= theta_high and f_K >= phi        -> Duplicate, join best
        S >= theta_high and f_K <  phi        -> Possible Duplicate (anti-chaining)
        S >= theta_low                        -> Possible Duplicate (review band)
        else                                  -> Non-Duplicate, new cluster
  Possible Duplicates wait for a PHI. In a simulation, `resolveDeferred(report, clusterId)` stands
  in for the PHI: True -> join the cluster, False -> new cluster. Without it, deferred reports
  start a new cluster (nothing is merged without a decision).

Medoid of K: the member with the highest sum of S to the other members (ties: the earliest added).
Comparisons are counted, and every S(r, q) is cached, so medoids are cheap to update.
"""
from dataclasses import dataclass, field

from engine.decision import DUPLICATE, NON_DUPLICATE, POSSIBLE
from engine.geohash import encode, neighbours


@dataclass
class Assignment:
    reportId: str
    decision: str
    clusterId: int                # the cluster the report ended in
    candidateId: object = None    # best candidate cluster (None if there was none)
    score: float = 0.0            # S(r, medoid of best)
    coverage: float = 0.0         # E(r, medoid of best)
    linkFraction: float = 0.0     # f_K of best
    comparisons: int = 0          # S computations for this report
    candidates: int = 0           # clusters retrieved by blocking
    reason: str = ""
    result: object = None         # FusionResult of (r, medoid of best), for the explanation


@dataclass
class Cluster:
    clusterId: int
    members: list = field(default_factory=list)   # Report objects, in arrival order
    medoidIndex: int = 0

    @property
    def medoid(self):
        return self.members[self.medoidIndex]


class ClusterStore:
    def __init__(self, compare, thetaLow, thetaHigh, eMin=0.5, phi=0.5, lam=7.0, precision=7,
                 blocking=True):
        """compare(a, b) must return an object with .score (S) and .coverage (E)."""
        if thetaLow > thetaHigh:
            raise ValueError("theta_low must be <= theta_high")
        if not 0 <= phi <= 1:
            raise ValueError("phi must be in [0, 1]")
        self.compare, self.thetaLow, self.thetaHigh = compare, thetaLow, thetaHigh
        self.eMin, self.phi, self.lam, self.precision, self.blocking = eMin, phi, lam, precision, blocking
        self.clusters, self.cell, self.clusterOf = {}, {}, {}   # id -> Cluster ; cell -> set(ids) ; rid -> id
        self.cache = {}
        self.comparisons = 0

    # --- helpers -------------------------------------------------------------------------
    def score(self, a, b):
        k = (a.reportId, b.reportId) if a.reportId <= b.reportId else (b.reportId, a.reportId)
        if k not in self.cache:
            self.cache[k] = self.compare(a, b)
            self.comparisons += 1
        return self.cache[k]

    def geohashOf(self, r):
        return None if r.lat is None or r.lon is None else encode(r.lat, r.lon, self.precision)

    def withinWindow(self, r, q):
        if r.reportedAt is None or q.reportedAt is None:
            return True   # missing time cannot exclude a candidate
        return abs((r.reportedAt - q.reportedAt).total_seconds()) / 86400.0 <= 3 * self.lam

    def candidates(self, r):
        if not self.blocking:
            return list(self.clusters.values())
        gh = self.geohashOf(r)
        if gh is None:
            return []   # no position: blocking cannot place it (spatial evidence missing)
        ids = set()
        for c in neighbours(gh):
            ids |= self.cell.get(c, set())
        out = []
        for cid in sorted(ids):
            K = self.clusters[cid]
            if any(self.withinWindow(r, q) for q in K.members):
                out.append(K)
        return out

    def updateMedoid(self, K):
        if len(K.members) <= 2:
            K.medoidIndex = 0
            return
        sums = [sum(self.score(m, o).score for o in K.members if o is not m) for m in K.members]
        K.medoidIndex = max(range(len(sums)), key=lambda i: (sums[i], -i))

    def addTo(self, r, cid=None):
        if cid is None:
            cid = len(self.clusters)
            self.clusters[cid] = Cluster(cid)
        K = self.clusters[cid]
        K.members.append(r)
        self.clusterOf[r.reportId] = cid
        gh = self.geohashOf(r)
        if gh is not None:
            self.cell.setdefault(gh, set()).add(cid)
        self.updateMedoid(K)
        return cid

    # --- main step -----------------------------------------------------------------------
    def process(self, r, resolveDeferred=None):
        before = self.comparisons
        cands = self.candidates(r)
        best = None   # (S, cluster, result, fK)
        for K in cands:
            res = self.score(r, K.medoid)
            fK = sum(1 for q in K.members if self.score(r, q).score >= self.thetaLow) / len(K.members)
            if best is None or res.score > best[0]:
                best = (res.score, K, res, fK)
        a = Assignment(reportId=r.reportId, decision=NON_DUPLICATE, clusterId=-1, candidates=len(cands))
        if best is None:
            a.reason = "no candidate cluster nearby"
            a.clusterId = self.addTo(r)
        else:
            s, K, res, fK = best
            a.candidateId, a.score, a.coverage, a.linkFraction, a.result = K.clusterId, s, res.coverage, fK, res
            if res.coverage < self.eMin:
                a.decision, a.reason = POSSIBLE, f"insufficient evidence (E = {res.coverage:.2f} < {self.eMin:g})"
            elif s >= self.thetaHigh and fK >= self.phi:
                a.decision, a.reason = DUPLICATE, f"S = {s:.2f} >= {self.thetaHigh:g} and f_K = {fK:.2f} >= {self.phi:g}"
            elif s >= self.thetaHigh:
                a.decision, a.reason = POSSIBLE, f"anti-chaining: f_K = {fK:.2f} < phi = {self.phi:g}"
            elif s >= self.thetaLow:
                a.decision, a.reason = POSSIBLE, f"S = {s:.2f} in review band"
            else:
                a.decision, a.reason = NON_DUPLICATE, f"S = {s:.2f} < {self.thetaLow:g}"
            if a.decision == DUPLICATE:
                a.clusterId = self.addTo(r, K.clusterId)
            elif a.decision == POSSIBLE and resolveDeferred is not None and resolveDeferred(r, K.clusterId):
                a.clusterId = self.addTo(r, K.clusterId)
            else:
                a.clusterId = self.addTo(r)
        a.comparisons = self.comparisons - before
        return a


def bcubed(predicted, truth):
    """B-cubed precision, recall, F1. predicted, truth: dict reportId -> cluster label."""
    ids = list(truth)
    if set(ids) != set(predicted):
        raise ValueError("predicted and truth must cover the same reports")
    byP, byT = {}, {}
    for i in ids:
        byP.setdefault(predicted[i], set()).add(i)
        byT.setdefault(truth[i], set()).add(i)
    p = r = 0.0
    for i in ids:
        C, G = byP[predicted[i]], byT[truth[i]]
        inter = len(C & G)
        p += inter / len(C)
        r += inter / len(G)
    p, r = p / len(ids), r / len(ids)
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)

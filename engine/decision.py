"""
(f) Three-way decision with evidence-coverage deferral.

  if E < E_min           -> Possible Duplicate  (insufficient evidence: defer to the PHI)
  elif S >= theta_high   -> Duplicate
  elif S >= theta_low    -> Possible Duplicate  (review band: defer to the PHI)
  else                   -> Non-Duplicate

theta_low and theta_high are chosen on the validation set to maximise F1 on the automatically
decided pairs (Duplicate / Non-Duplicate), subject to deferral rate <= beta (review budget, 20%).
Ties: higher automatic F1, then lower deferral rate, then higher theta_high, then higher theta_low.

Automatic metrics: only the pairs that were not deferred count. A "Duplicate" decision is a
positive prediction, "Non-Duplicate" a negative one.
"""
from dataclasses import dataclass

import numpy as np

DUPLICATE = "Duplicate"
POSSIBLE = "Possible Duplicate"
NON_DUPLICATE = "Non-Duplicate"
DEFAULT_E_MIN = 0.5
DEFAULT_BETA = 0.20


@dataclass
class Decision:
    label: str
    reason: str
    deferred: bool


def decide(score, coverage, thetaLow, thetaHigh, eMin=DEFAULT_E_MIN):
    if thetaLow > thetaHigh:
        raise ValueError("theta_low must be <= theta_high")
    if coverage < eMin:
        return Decision(POSSIBLE, f"insufficient evidence (E = {coverage:.2f} < E_min = {eMin:g})", True)
    if score >= thetaHigh:
        return Decision(DUPLICATE, f"S = {score:.2f} >= theta_high = {thetaHigh:g}", False)
    if score >= thetaLow:
        return Decision(POSSIBLE, f"S = {score:.2f} in review band [{thetaLow:g}, {thetaHigh:g})", True)
    return Decision(NON_DUPLICATE, f"S = {score:.2f} < theta_low = {thetaLow:g}", False)


def _f1(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def threeWayMetrics(scores, coverages, y, thetaLow, thetaHigh, eMin=DEFAULT_E_MIN):
    s, e, y = np.asarray(scores, float), np.asarray(coverages, float), np.asarray(y, int)
    if thetaLow > thetaHigh:
        raise ValueError("theta_low must be <= theta_high")
    lowE = e < eMin
    dup = ~lowE & (s >= thetaHigh)
    band = ~lowE & (s >= thetaLow) & (s < thetaHigh)
    non = ~lowE & (s < thetaLow)
    deferred = lowE | band
    tp = int((dup & (y == 1)).sum()); fp = int((dup & (y == 0)).sum())
    fn = int((non & (y == 1)).sum()); tn = int((non & (y == 0)).sum())
    p, r, f1 = _f1(tp, fp, fn)
    n = len(s)
    return {"thetaLow": thetaLow, "thetaHigh": thetaHigh, "eMin": eMin, "n": n,
            "nAuto": int((~deferred).sum()), "nDeferred": int(deferred.sum()),
            "nDeferredLowE": int(lowE.sum()), "nDeferredBand": int(band.sum()),
            "deferralRate": deferred.sum() / n if n else 0.0,
            "autoPrecision": p, "autoRecall": r, "autoF1": f1, "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "deferredPositives": int((deferred & (y == 1)).sum())}


def chooseThresholds(scores, coverages, y, eMin=DEFAULT_E_MIN, beta=DEFAULT_BETA, grid=None):
    """Best (theta_low, theta_high) on a grid, with deferral rate <= beta. Returns the metrics dict."""
    grid = sorted(set(np.round(np.arange(0.01, 1.0, 0.01), 2)) if grid is None else grid)
    best, bestKey = None, None
    for i, lo in enumerate(grid):
        for hi in grid[i:]:
            m = threeWayMetrics(scores, coverages, y, lo, hi, eMin)
            if m["deferralRate"] > beta + 1e-12:
                continue
            key = (round(m["autoF1"], 12), -m["deferralRate"], hi, lo)
            if bestKey is None or key > bestKey:
                best, bestKey = m, key
    if best is None:
        raise ValueError("no threshold pair meets the review budget (E < E_min alone defers too many pairs)")
    return best

"""
DengueFusion - Weeks 13-14: tune EVERY method on the VALIDATION split with the same search
budget, then freeze the chosen parameters (Section 3.7.4 / 3.9.1, Table 3.4, Appendix D).

Methods: B1 (distance + time), B2 (TF-IDF text), B3 (Fellegi-Sunter), B4 (linear sum),
         P (G-MSTEF), A1 (no CCN), A2 (fixed sigma), A3 (no status reset), A4 (no gates / coverage).
         A5 (pairwise, no clusters) has no parameters of its own: it reuses P's frozen values.

Protocol
  - Only train.csv and val.csv are read. The sealed test file is never opened here.
    train = CCN / TF-IDF IDFs and the B3 EM (as before); val = every choice below.
  - Same budget: each method gets at most BUDGET trials (default 2000). A trial is one setting of
    the method's parameters; inside every trial the decision threshold is swept the same way for
    every method (0.01 to 0.99, step 0.01; B3: 99 points between its min and max match weight).
    If a method's grid is not bigger than the budget it is searched fully, otherwise BUDGET
    settings are drawn from the grid at random (seed 42), always including the reference setting.
  - Objective of stage 1: pairwise F1 on val in binary mode (one threshold), the same for all.
  - Ties (equal F1): the setting closest to the method's reference setting (Table 3.4 initial
    values for P and A1-A4), then the higher threshold (fewer automatic merges).
  - Stage 2 (P, A1-A4): with the stage-1 S frozen, E_min on {0.4, 0.5, 0.6} and theta_low /
    theta_high (0.01 grid) maximise automatic F1 with deferral <= beta = 20% (module f).
    A4 has no coverage deferral (score band only), so E_min is not used for it.
  - Stage 3 (P): phi on {0.3, 0.5, 0.7} maximises B-cubed F1 of the val stream simulation (module g).
  - Sensitivity only (never used to choose): a_0, beta, P on the FULL grid (unequal budget),
    and the frozen settings scored on train (a check for over-fitting to val).

Run from the repo root (C:\\denguefusion), after splitData.py:
  python experiments\\tuneAll.py                 # tune all, write config\\frozenParams.json
  python experiments\\tuneAll.py --budget 5000   # other budget (same for every method)
  python experiments\\tuneAll.py --force         # re-freeze (logged in freezeBreakLog.txt)

Outputs:
  config/frozenParams.json                       frozen parameters of every method (the register)
  experiments/results/b1Params.json ... b4Params.json   read by baselines\\b*.py --final
  experiments/results/tuning/parameterRegister.csv     Appendix D, Table D.1 rows
  experiments/results/tuning/<M>Trials.csv             every trial: parameters, val F1 (logged)
  experiments/results/tuning/<M>ThreeWay.csv           stage 2 per E_min
  experiments/results/tuning/phiGrid.csv               stage 3
  experiments/results/tuning/sensitivity.csv           a_0, beta, full grid, train check
  experiments/results/tuning/<M>FrozenValPredictions.csv   pair_id, pred_label, score
  experiments/results/resultsLog.csv                   one "frozen" row per method (via evaluate.py)
"""
import argparse, itertools, json, math, os, random, sys, time
from datetime import datetime

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "experiments"))
sys.path.insert(0, os.path.join(ROOT, "baselines"))
from evaluate import evaluate, report, log, RESULTS_DIR, DEFAULT_SPLITS, DEFAULT_KEY, FROZEN_CONFIG  # noqa: E402
from runEngine import reportsOf, DEFAULT_LEXICON  # noqa: E402
from simulateStream import truthOf  # noqa: E402
import b1DistanceTime as b1  # noqa: E402
import b2TextTfidf as b2  # noqa: E402
import b3FellegiSunter as b3  # noqa: E402
import b4LinearSum as b4  # noqa: E402
import engine  # noqa: E402
from engine.ccn import Ccn  # noqa: E402
from engine.cluster import ClusterStore, bcubed  # noqa: E402
from engine.config import buildEngine  # noqa: E402
from engine.context import Context  # noqa: E402
from engine.decision import chooseThresholds  # noqa: E402
from engine.fusion import FEATURES, DEFAULT_WEIGHTS  # noqa: E402
from engine.lexicon import Lexicon  # noqa: E402
from engine.spatial import Spatial, SITE_SCALE_M, CLASS_ORDER  # noqa: E402
from engine.temporal import Temporal, isStatusReset  # noqa: E402

ENC = "utf-8-sig"
TUNE_DIR = os.path.join(RESULTS_DIR, "tuning")
THRESHOLDS = np.round(np.arange(1, 100) / 100, 2)
SEED = 42

# ---- search space (Table 3.4 and Appendix D) --------------------------------------------------
WEIGHT_STEP = 0.05
SIGMA_SITE_GRID = {"point": (3.0, 5.0, 10.0), "property": (10.0, 20.0, 30.0), "large": (30.0, 50.0, 75.0)}
FIXED_SIGMA_GRID = (10.0, 25.0, 50.0, 100.0)          # A2: one sigma for every pair
KAPPA_GRID = (2.0, 3.0, 4.0)
LAMBDA_GRID = (3.0, 5.0, 7.0, 10.0, 14.0)
RHO_GRID = (0.25, 0.5, 0.75)
E_MIN_GRID = (0.4, 0.5, 0.6)
PHI_GRID = (0.3, 0.5, 0.7)
BETA = 0.20                                             # fixed by design
DEFAULT_ACCURACY_M = 30.0                               # a_0, fixed
B1_DIST_GRID = tuple(range(10, 501, 10))
B1_DAYS_GRID = tuple(t / 10 for t in range(5, 141, 5))
NGRAM_GRID = tuple((lo, hi) for lo in (1, 2, 3) for hi in range(max(lo, 2), 7))   # 14 ranges
B4_RADIUS_GRID = (10.0, 25.0, 50.0, 100.0)
B4_WINDOW_GRID = (3.0, 5.0, 7.0, 10.0, 14.0)
SENS_A0 = (10.0, 20.0, 30.0, 40.0, 50.0)
SENS_BETA = (0.05, 0.10, 0.20, 0.30)

# Table 3.4 initial values = reference setting of P and A1-A4 (used only to break ties)
REF_ENGINE = {"weights": dict(DEFAULT_WEIGHTS), "sigmaSiteM": dict(SITE_SCALE_M), "fixedSigmaM": 50.0,
              "kappa": 3.0, "lambdaDays": 7.0, "rho": 0.5}
ENGINE_VARIANTS = {
    "P":  {"textMode": "ccn", "adaptiveSpatial": True, "statusAware": True,
           "gates": ["space", "status", "conflict"], "renormalise": True},
    "A1": {"textMode": "tfidf", "adaptiveSpatial": True, "statusAware": True,
           "gates": ["space", "status", "conflict"], "renormalise": True},
    "A2": {"textMode": "ccn", "adaptiveSpatial": False, "statusAware": True,
           "gates": ["space", "status", "conflict"], "renormalise": True},
    "A3": {"textMode": "ccn", "adaptiveSpatial": True, "statusAware": False,
           "gates": ["space", "status", "conflict"], "renormalise": True},
    "A4": {"textMode": "ccn", "adaptiveSpatial": True, "statusAware": True, "gates": [], "renormalise": False},
}
DESCRIPTION = {"B1": "distance + days thresholds", "B2": "TF-IDF text cosine", "B3": "Fellegi-Sunter (EM)",
               "B4": "linear weighted sum (fixed radius, window)", "P": "G-MSTEF (full)",
               "A1": "P without CCN (TF-IDF text)", "A2": "P with fixed sigma", "A3": "P without status reset",
               "A4": "P without gates and coverage (linear, score-band defer)"}


# ---- helpers ----------------------------------------------------------------------------------
def f1Matrix(y, S, thresholds=THRESHOLDS):
    """F1 for every row of S (k x n) and every threshold -> (k x len(thresholds)); also P and R."""
    y = np.asarray(y, bool)
    pred = S[:, None, :] >= thresholds[None, :, None]
    tp = (pred & y).sum(-1)
    fp = (pred & ~y).sum(-1)
    fn = y.sum() - tp
    f1 = np.where(tp > 0, 2 * tp / np.maximum(2 * tp + fp + fn, 1), 0.0)
    prec = np.where(tp + fp > 0, tp / np.maximum(tp + fp, 1), 0.0)
    rec = tp / max(int(y.sum()), 1)
    return f1, prec, rec


def bestColumn(f1row):
    """Index of the best threshold; ties -> the HIGHER threshold (fewer automatic merges)."""
    best = f1row.max()
    return int(np.flatnonzero(np.isclose(f1row, best, rtol=0, atol=1e-12))[-1])


def weightSets(names, total, step=WEIGHT_STEP, fixed=None):
    """All weight dicts on a step grid, non-negative, over `names` summing to `total`; plus fixed ones."""
    k = int(round(total / step))
    out = []
    for combo in itertools.product(range(k + 1), repeat=len(names)):
        if sum(combo) == k:
            w = {n: round(c * step, 4) for n, c in zip(names, combo)}
            w.update(fixed or {})
            out.append(w)
    return out


def sampleTrials(grid, budget, reference, seed=SEED):
    """Whole grid if it fits the budget, else `budget` settings at random (reference always in)."""
    if len(grid) <= budget:
        return list(grid), False
    refKey = json.dumps(reference, sort_keys=True)
    rest = [g for g in grid if json.dumps(g, sort_keys=True) != refKey]
    picked = random.Random(seed).sample(rest, budget - 1)
    return [reference] + picked, True


def distanceTo(cfg, ref, ranges):
    """Normalised L1 distance to the reference setting (tie-break only)."""
    d = 0.0
    for k, r in ranges.items():
        a, b = cfg.get(k), ref.get(k)
        if a is None or b is None:
            continue
        if isinstance(a, dict):
            d += sum(abs(a[x] - b[x]) / r for x in a if x in b)
        elif isinstance(a, (tuple, list)):
            d += sum(abs(x - y) / r for x, y in zip(a, b))
        else:
            d += abs(a - b) / r
    return d


def pickBest(rows, ref, ranges):
    """rows: list of dicts with 'f1', 'threshold', 'params'. Best F1 -> closest to ref -> higher threshold."""
    for r in rows:
        r["distToRef"] = distanceTo(r["params"], ref, ranges)
    return sorted(rows, key=lambda r: (-round(r["f1"], 12), round(r["distToRef"], 12), -r["threshold"]))[0]


def labelsOf(pairs, key):
    return pairs[["pair_id"]].merge(key[["pair_id", "true_label"]], on="pair_id", how="left").true_label.to_numpy()


def flat(params):
    out = {}
    for k, v in params.items():
        if isinstance(v, dict):
            out.update({f"{k}.{x}": y for x, y in v.items()})
        elif isinstance(v, (tuple, list)):
            out[k] = "-".join(str(x) for x in v)
        else:
            out[k] = v
    return out


def saveTrials(name, rows):
    df = pd.DataFrame([{**flat(r["params"]), "threshold": r["threshold"], "f1": round(r["f1"], 4),
                        "precision": round(r["precision"], 4), "recall": round(r["recall"], 4)} for r in rows])
    df.to_csv(os.path.join(TUNE_DIR, f"{name}Trials.csv"), index=False, encoding=ENC)


# ---- baselines --------------------------------------------------------------------------------
def tuneB1(val, y, budget):
    grid = [{"distance_m": float(d), "days": t} for d in B1_DIST_GRID for t in B1_DAYS_GRID]
    trials, sampled = sampleTrials(grid, budget, {"distance_m": 10.0, "days": 0.5})
    yb = y.astype(bool)
    rows = []
    for p in trials:
        pred = ((val.distance_m.to_numpy() <= p["distance_m"]) & (val.days_apart.to_numpy() <= p["days"]))
        tp = int((pred & yb).sum()); fp = int((pred & ~yb).sum()); fn = int((~pred & yb).sum())
        f1 = 2 * tp / (2 * tp + fp + fn) if tp else 0.0
        rows.append({"params": p, "threshold": 0.0, "f1": f1, "precision": tp / (tp + fp) if tp + fp else 0.0,
                     "recall": tp / (tp + fn) if tp + fn else 0.0})
    # ties -> tighter thresholds (unchanged from step 1): reference = the smallest corner
    best = pickBest(rows, {"distance_m": 10.0, "days": 0.5}, {"distance_m": 490.0, "days": 13.5})
    return rows, best, len(grid), sampled


def ngramModels(train):
    texts = b2.trainTexts(train)
    return {ng: b2.TfIdf().fit(texts, *ng) for ng in NGRAM_GRID}


def tuneB2(val, y, budget, models):
    grid = [{"ngram": list(ng)} for ng in NGRAM_GRID]
    trials, sampled = sampleTrials(grid, budget, {"ngram": [2, 4]})
    rows = []
    for p in trials:
        s = b2.scores(models[tuple(p["ngram"])], val)
        f1, pr, rc = f1Matrix(y, s[None, :])
        j = bestColumn(f1[0])
        rows.append({"params": p, "threshold": float(THRESHOLDS[j]), "f1": float(f1[0, j]),
                     "precision": float(pr[0, j]), "recall": float(rc[0, j]), "scores": s})
    best = pickBest(rows, {"ngram": [2, 4]}, {"ngram": 5.0})
    return rows, best, len(grid), sampled


def tuneB3(train, val, y, budget, models):
    grid = [{"ngram": list(ng)} for ng in NGRAM_GRID]
    trials, sampled = sampleTrials(grid, budget, {"ngram": [2, 4]})
    rows = []
    for p in trials:
        model = models[tuple(p["ngram"])]
        lvTrain, nLevels = b3.levels(train, model)
        lam, m, u = b3.runEm(lvTrain, nLevels)
        lvVal, _ = b3.levels(val, model)
        w = b3.weights(lvVal, m, u)
        ts = np.round(np.linspace(w.min(), w.max(), 99), 4)
        f1, pr, rc = f1Matrix(y, w[None, :], ts)
        j = bestColumn(f1[0])
        rows.append({"params": p, "threshold": float(ts[j]), "f1": float(f1[0, j]), "precision": float(pr[0, j]),
                     "recall": float(rc[0, j]), "scores": w, "em": (lam, m, u)})
    best = pickBest(rows, {"ngram": [2, 4]}, {"ngram": 5.0})
    return rows, best, len(grid), sampled


def tuneB4(val, y, budget, model):
    names = ["T", "G", "M"] + (["C"] if set(b4.CATEGORY_COLUMNS) <= set(val.columns) else [])
    ref = {"weights": snap({k: DEFAULT_WEIGHTS[k] for k in names}), "radiusM": 100.0, "windowDays": 14.0}
    grid = [{"weights": w, "radiusM": r, "windowDays": wd}
            for w in weightSets(names, 1.0) for r in B4_RADIUS_GRID for wd in B4_WINDOW_GRID]
    trials, sampled = sampleTrials(grid, budget, ref)
    feats = {}
    rows = []
    for p in trials:
        k = (p["radiusM"], p["windowDays"])
        if k not in feats:
            feats[k] = b4.features(val, model, *k)
        s = b4.combine(feats[k], p["weights"])
        f1, pr, rc = f1Matrix(y, s[None, :])
        j = bestColumn(f1[0])
        rows.append({"params": p, "threshold": float(THRESHOLDS[j]), "f1": float(f1[0, j]),
                     "precision": float(pr[0, j]), "recall": float(rc[0, j])})
    best = pickBest(rows, ref, {"weights": 1.0, "radiusM": 90.0, "windowDays": 11.0})
    best["scores"] = b4.combine(feats[(best["params"]["radiusM"], best["params"]["windowDays"])],
                                best["params"]["weights"])
    return rows, best, len(grid), sampled, names


def snap(w, step=WEIGHT_STEP):
    """Renormalise weights to sum 1 and round to the step grid (largest remainder keeps the sum)."""
    tot = sum(w.values())
    raw = {k: v / tot / step for k, v in w.items()}
    base = {k: math.floor(v) for k, v in raw.items()}
    left = int(round(1 / step)) - sum(base.values())
    for k in sorted(raw, key=lambda k: raw[k] - base[k], reverse=True)[:left]:
        base[k] += 1
    return {k: round(v * step, 4) for k, v in base.items()}


# ---- G-MSTEF family: per-pair raw quantities, then vectorised S ---------------------------------
def pairTable(pairs, reps, ccn, ccnTfidf):
    """Everything S depends on that does NOT depend on a tuned parameter."""
    sp, tm, cx = Spatial(), Temporal(statusAware=True), Context()
    rows = []
    for p in pairs.itertuples(index=False):
        a, b = reps[p.report_id_a], reps[p.report_id_b]
        t = ccn.evidence(a, b)
        t1 = ccnTfidf.evidence(a, b)
        g = sp.evidence(a, b)
        m = tm.evidence(a, b)
        c = cx.evidence(a, b)
        ctA, ctB = set(t.details["ctA"]), set(t.details["ctB"])
        earlier, later = (a, b) if (a.reportedAt and b.reportedAt and a.reportedAt <= b.reportedAt) else (b, a)
        rows.append({
            "pair_id": p.pair_id, "T": t.score, "mT": t.mask, "TA1": t1.score, "mTA1": t1.mask,
            "conflict": int(bool(ctA) and bool(ctB) and not (ctA & ctB)),
            "mG": g.mask, "d": g.details["distanceM"] if g.mask else 0.0,
            "accA": np.nan if a.accuracyM is None else a.accuracyM,
            "accB": np.nan if b.accuracyM is None else b.accuracyM,
            "siteClass": g.details["siteClass"] or "property",
            "mM": m.mask, "dt": m.details["deltaDays"] if m.mask else 0.0,
            "reset": int(m.mask == 1 and isStatusReset(earlier, later)),
            "C": c.score, "mC": c.mask})
    return pd.DataFrame(rows)


def engineScores(tab, W, variant, sigmaSite=None, fixedSigma=None, a0=DEFAULT_ACCURACY_M,
                 lam=7.0, kappa=3.0, rho=0.5):
    """S and E for every weight row of W (k x 4, order FEATURES) and every pair of tab -> (k x n)."""
    tKey = "TA1" if variant["textMode"] == "tfidf" else "T"
    d = tab.d.to_numpy()
    if variant["adaptiveSpatial"]:
        accA = np.where(np.isnan(tab.accA.to_numpy(float)), a0, tab.accA.to_numpy(float))
        accB = np.where(np.isnan(tab.accB.to_numpy(float)), a0, tab.accB.to_numpy(float))
        ss = tab.siteClass.map(sigmaSite).to_numpy(float)
        sigma = np.sqrt(accA ** 2 + accB ** 2 + ss ** 2)
    else:
        sigma = np.full(len(tab), float(fixedSigma))
    mG = tab.mG.to_numpy()
    G = np.where(mG == 1, np.exp(-(d ** 2) / (2 * sigma ** 2)), 0.0)
    mM = tab.mM.to_numpy()
    reset = (tab.reset.to_numpy() == 1) & variant["statusAware"]
    M = np.where((mM == 1) & ~reset, np.exp(-tab.dt.to_numpy() / lam), 0.0)
    s = np.stack([tab[tKey].to_numpy(), G, M, tab.C.to_numpy()], 1)
    m = np.stack([tab["m" + tKey].to_numpy(), mG, mM, tab.mC.to_numpy()], 1).astype(float)
    s = s * m
    E = W @ m.T
    raw = W @ s.T
    base = np.divide(raw, E, out=np.zeros_like(raw), where=E > 0) if variant["renormalise"] else raw
    g = np.ones(len(tab))
    gates = variant["gates"]
    if "space" in gates:
        g = g * np.where((mG == 1) & (d / sigma > kappa), 0.0, 1.0)
    if "status" in gates:
        g = g * np.where(reset, 0.0, 1.0)
    if "conflict" in gates:
        g = g * np.where(tab.conflict.to_numpy() == 1, 1.0 - rho, 1.0)
    return np.minimum(1.0, base * g[None, :]), E


def engineGrid(variant, cAvailable):
    if cAvailable:
        ws = weightSets(list(FEATURES), 1.0)
    else:   # C missing for every val pair: w_C cannot be chosen from data -> fixed at its initial value
        ws = weightSets(["T", "G", "M"], 1.0 - DEFAULT_WEIGHTS["C"], fixed={"C": DEFAULT_WEIGHTS["C"]})
    if variant["adaptiveSpatial"]:
        spatial = [{"sigmaSiteM": {"point": a, "property": b, "large": c}}
                   for a in SIGMA_SITE_GRID["point"] for b in SIGMA_SITE_GRID["property"]
                   for c in SIGMA_SITE_GRID["large"]]
    else:
        spatial = [{"fixedSigmaM": s} for s in FIXED_SIGMA_GRID]
    kap = KAPPA_GRID if "space" in variant["gates"] else (None,)
    rho = RHO_GRID if "conflict" in variant["gates"] else (None,)
    grid = []
    for sp, k, lam, r in itertools.product(spatial, kap, LAMBDA_GRID, rho):
        for w in ws:
            p = {"weights": w, **sp, "lambdaDays": lam}
            if k is not None:
                p["kappa"] = k
            if r is not None:
                p["rho"] = r
            grid.append(p)
    return grid


def engineReference(variant, grid):
    ref = {"weights": dict(DEFAULT_WEIGHTS), "lambdaDays": REF_ENGINE["lambdaDays"]}
    ref.update({"sigmaSiteM": dict(REF_ENGINE["sigmaSiteM"])} if variant["adaptiveSpatial"]
               else {"fixedSigmaM": REF_ENGINE["fixedSigmaM"]})
    if "kappa" in grid[0]:
        ref["kappa"] = REF_ENGINE["kappa"]
    if "rho" in grid[0]:
        ref["rho"] = REF_ENGINE["rho"]
    return ref


ENGINE_RANGES = {"weights": 1.0, "sigmaSiteM": 45.0, "fixedSigmaM": 90.0, "kappa": 2.0, "lambdaDays": 11.0,
                 "rho": 0.5}


def evalEngineTrials(tab, y, variant, trials, a0=DEFAULT_ACCURACY_M):
    """Group trials by their non-weight part, score all weight rows of a group at once."""
    groups = {}
    for i, p in enumerate(trials):
        k = json.dumps({x: v for x, v in p.items() if x != "weights"}, sort_keys=True)
        groups.setdefault(k, []).append(i)
    rows = [None] * len(trials)
    for k, idx in groups.items():
        q = json.loads(k)
        W = np.array([[trials[i]["weights"][f] for f in FEATURES] for i in idx])
        S, _ = engineScores(tab, W, variant, sigmaSite=q.get("sigmaSiteM"), fixedSigma=q.get("fixedSigmaM"),
                            a0=a0, lam=q["lambdaDays"], kappa=q.get("kappa", 3.0), rho=q.get("rho", 0.5))
        f1, pr, rc = f1Matrix(y, S)
        for r, i in enumerate(idx):
            j = bestColumn(f1[r])
            rows[i] = {"params": trials[i], "threshold": float(THRESHOLDS[j]), "f1": float(f1[r, j]),
                       "precision": float(pr[r, j]), "recall": float(rc[r, j])}
    return rows


def scoresOf(tab, variant, p, a0=DEFAULT_ACCURACY_M):
    W = np.array([[p["weights"][f] for f in FEATURES]])
    S, E = engineScores(tab, W, variant, sigmaSite=p.get("sigmaSiteM"), fixedSigma=p.get("fixedSigmaM"), a0=a0,
                        lam=p["lambdaDays"], kappa=p.get("kappa", 3.0), rho=p.get("rho", 0.5))
    return S[0], E[0]


def engineCfg(variant, p, threshold):
    cfg = {**variant, "ngramMin": 3, "ngramMax": 5, "weights": p["weights"], "defaultAccuracyM": DEFAULT_ACCURACY_M,
           "sigmaSiteM": p.get("sigmaSiteM", dict(SITE_SCALE_M)), "fixedSigmaM": p.get("fixedSigmaM"),
           "lambdaDays": p["lambdaDays"], "kappa": p.get("kappa", 3.0), "rho": p.get("rho", 0.5),
           "binaryThreshold": threshold}
    return cfg


def checkAgainstEngine(cfg, pairs, reps, lexicon, trainReps, S):
    """The vectorised S must equal engine.compare() pair by pair (same code as the final run)."""
    eng = buildEngine(cfg, lexicon, trainReps)
    s = np.array([eng.compare(reps[a], reps[b]).score for a, b in zip(pairs.report_id_a, pairs.report_id_b)])
    diff = float(np.abs(s - S).max())
    if diff > 1e-9:
        raise SystemExit(f"vectorised S differs from the engine by {diff}: stop, the tuning would be wrong")
    return diff


# ---- main -------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--splits", default=DEFAULT_SPLITS)
    ap.add_argument("--lexicon", default=DEFAULT_LEXICON)
    ap.add_argument("--budget", type=int, default=2000, help="max trials per method (same for all)")
    ap.add_argument("--force", action="store_true", help="re-freeze even if config/frozenParams.json exists")
    ap.add_argument("--skipFullGrid", action="store_true", help="skip the unequal-budget full-grid check of P")
    args = ap.parse_args()
    if os.path.exists(FROZEN_CONFIG) and not args.force:
        raise SystemExit("config/frozenParams.json exists: parameters are already frozen. Use --force to re-freeze.")
    if os.path.exists(FROZEN_CONFIG):
        with open(os.path.join(RESULTS_DIR, "freezeBreakLog.txt"), "a", encoding="utf-8") as f:
            f.write(f"{datetime.now().isoformat(timespec='seconds')}  tuneAll.py --force (re-freeze)\n")
    os.makedirs(TUNE_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(FROZEN_CONFIG), exist_ok=True)
    t0 = time.time()

    train = pd.read_csv(os.path.join(args.splits, "train.csv"), encoding=ENC)
    val = pd.read_csv(os.path.join(args.splits, "val.csv"), encoding=ENC)
    with open(os.path.join(args.splits, "splitManifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    key = pd.read_csv(DEFAULT_KEY, encoding=ENC)
    yVal, yTrain = labelsOf(val, key), labelsOf(train, key)
    print(f"Tuning on val: {len(val)} pairs ({int(yVal.sum())} duplicates). Budget {args.budget} trials per method.")
    print("The sealed test split is not read by this script.\n")

    register, frozen, summary, sens = [], {}, [], []

    def official(name, pred, note):
        pred.to_csv(os.path.join(TUNE_DIR, f"{name}FrozenValPredictions.csv"), index=False, encoding=ENC)
        m = evaluate(pred, split="val", method=f"{name} (frozen)")
        log(m, note)
        return m

    def addSummary(name, m, nTrials, gridSize, sampled, trainF1):
        summary.append({"method": name, "description": DESCRIPTION[name], "gridSize": gridSize, "trials": nTrials,
                        "search": "random from grid" if sampled else "full grid",
                        "valPrecision": round(m["precision"], 4), "valRecall": round(m["recall"], 4),
                        "valF1": round(m["f1"], 4), "trainF1": None if trainF1 is None else round(trainF1, 4)})
        print(f"  {name:3s} val F1 {m['f1']:.3f} (P {m['precision']:.3f}, R {m['recall']:.3f}); "
              f"{nTrials} of {gridSize} settings ({'random' if sampled else 'full'}); train F1 {trainF1:.3f}")

    def f1Of(y, pred):
        y, pred = np.asarray(y, bool), np.asarray(pred, bool)
        tp = (y & pred).sum(); fp = (~y & pred).sum(); fn = (y & ~pred).sum()
        return 2 * tp / (2 * tp + fp + fn) if tp else 0.0

    # ---- B1 ----
    print("Stage 1 (binary F1 on val):")
    rows, best, gs, smp = tuneB1(val, yVal, args.budget)
    saveTrials("b1", rows)
    p = best["params"]
    m = official("B1", b1.predict(val, p["distance_m"], p["days"]), f"D={p['distance_m']:g}m T={p['days']:g}d (frozen, tuneAll)")
    trF1 = f1Of(yTrain, b1.predict(train, p["distance_m"], p["days"]).pred_label)
    frozen["B1"] = {"distance_m": p["distance_m"], "days": p["days"]}
    with open(os.path.join(RESULTS_DIR, "b1Params.json"), "w", encoding="utf-8") as f:
        json.dump({**frozen["B1"], "tunedOn": "val", "frozenBy": "tuneAll.py"}, f, indent=2)
    register += [["B1", "distance D (m)", "10-500 step 10", p["distance_m"], m["f1"]],
                 ["B1", "days T", "0.5-14 step 0.5", p["days"], m["f1"]]]
    addSummary("B1", m, len(rows), gs, smp, trF1)

    # ---- B2 ----
    models = ngramModels(args.splits)
    rows, best, gs, smp = tuneB2(val, yVal, args.budget, models)
    saveTrials("b2", rows)
    ng, th = best["params"]["ngram"], best["threshold"]
    m = official("B2", b2.predict(val, best["scores"], th), f"S={th:g} char{ng[0]}-{ng[1]} (frozen, tuneAll)")
    trF1 = f1Of(yTrain, b2.scores(models[tuple(ng)], train) >= th)
    frozen["B2"] = {"ngramMin": ng[0], "ngramMax": ng[1], "threshold": th}
    with open(os.path.join(RESULTS_DIR, "b2Params.json"), "w", encoding="utf-8") as f:
        json.dump({**frozen["B2"], "idfFittedOn": "train", "thresholdTunedOn": "val", "frozenBy": "tuneAll.py"}, f, indent=2)
    register += [["B2", "char n-gram range", "(lo, hi), lo 1-3, hi 2-6", f"{ng[0]}-{ng[1]}", m["f1"]],
                 ["B2", "cosine threshold", "0.01-0.99 step 0.01", th, m["f1"]]]
    addSummary("B2", m, len(rows), gs, smp, trF1)

    # ---- B3 ----
    rows, best, gs, smp = tuneB3(train, val, yVal, args.budget, models)
    saveTrials("b3", [{k: v for k, v in r.items() if k not in ("scores", "em")} for r in rows])
    ng, th = best["params"]["ngram"], best["threshold"]
    lam, mm, uu = best["em"]
    m = official("B3", b3.predict(val, best["scores"], th), f"W>={th:g} char{ng[0]}-{ng[1]} EM on train (frozen, tuneAll)")
    lvTr, _ = b3.levels(train, models[tuple(ng)])
    trF1 = f1Of(yTrain, b3.weights(lvTr, mm, uu) >= th)
    frozen["B3"] = {"ngramMin": ng[0], "ngramMax": ng[1], "threshold": th, "emMatchShare": round(float(lam), 4)}
    with open(os.path.join(RESULTS_DIR, "b3Params.json"), "w", encoding="utf-8") as f:
        json.dump({"threshold": th, "lambda": lam, "ngramMin": ng[0], "ngramMax": ng[1],
                   "m": {k: v.tolist() for k, v in mm.items()}, "u": {k: v.tolist() for k, v in uu.items()},
                   "textEdges": b3.TEXT_EDGES, "distEdges": b3.DIST_EDGES, "timeEdges": b3.TIME_EDGES,
                   "emFittedOn": "train (unlabelled)", "thresholdTunedOn": "val", "frozenBy": "tuneAll.py"}, f, indent=2)
    register += [["B3", "char n-gram range", "(lo, hi), lo 1-3, hi 2-6", f"{ng[0]}-{ng[1]}", m["f1"]],
                 ["B3", "match-weight threshold W", "99 points min-max", th, m["f1"]]]
    addSummary("B3", m, len(rows), gs, smp, trF1)

    # ---- B4 ----
    b2Model = models[(frozen["B2"]["ngramMin"], frozen["B2"]["ngramMax"])]
    rows, best, gs, smp, names = tuneB4(val, yVal, args.budget, b2Model)
    saveTrials("b4", rows)
    p, th = best["params"], best["threshold"]
    m = official("B4", b4.predict(val, best["scores"], th),
                 "w=" + "/".join(f"{k}{v:g}" for k, v in p["weights"].items())
                 + f" R={p['radiusM']:g}m W={p['windowDays']:g}d S>={th:g} (frozen, tuneAll)")
    trF1 = f1Of(yTrain, b4.combine(b4.features(train, b2Model, p["radiusM"], p["windowDays"]), p["weights"]) >= th)
    frozen["B4"] = {"weights": p["weights"], "radiusM": p["radiusM"], "windowDays": p["windowDays"], "threshold": th,
                    "ngramMin": frozen["B2"]["ngramMin"], "ngramMax": frozen["B2"]["ngramMax"]}
    with open(os.path.join(RESULTS_DIR, "b4Params.json"), "w", encoding="utf-8") as f:
        json.dump({**frozen["B4"], "tunedOn": "val", "frozenBy": "tuneAll.py"}, f, indent=2)
    register += [["B4", "weights " + ",".join(names), "step 0.05, sum 1",
                  "/".join(f"{p['weights'][k]:g}" for k in names), m["f1"]],
                 ["B4", "fixed radius R (m)", "{10, 25, 50, 100}", p["radiusM"], m["f1"]],
                 ["B4", "fixed window W (days)", "{3, 5, 7, 10, 14}", p["windowDays"], m["f1"]],
                 ["B4", "threshold", "0.01-0.99 step 0.01", th, m["f1"]]]
    addSummary("B4", m, len(rows), gs, smp, trF1)

    # ---- G-MSTEF and ablations ----
    lexicon = Lexicon.load(args.lexicon)
    trainReps, valReps = reportsOf(train), reportsOf(val)
    ccn = Ccn(lexicon).fit(trainReps.values())
    ccnTf = Ccn(lexicon, textMode="tfidf").fit(trainReps.values())
    tabVal = pairTable(val, valReps, ccn, ccnTf)
    tabTrain = pairTable(train, trainReps, ccn, ccnTf)
    cAvailable = bool(tabVal.mC.any())
    engineState = {}
    for name, variant in ENGINE_VARIANTS.items():
        grid = engineGrid(variant, cAvailable)
        ref = engineReference(variant, grid)
        trials, smp = sampleTrials(grid, args.budget, ref)
        rows = evalEngineTrials(tabVal, yVal, variant, trials)
        saveTrials(name.lower(), rows)
        best = pickBest(rows, ref, ENGINE_RANGES)
        p, th = best["params"], best["threshold"]
        S, E = scoresOf(tabVal, variant, p)
        cfg = engineCfg(variant, p, th)
        diff = checkAgainstEngine(cfg, val, valReps, lexicon, trainReps.values(), S)
        pred = val[["pair_id"]].assign(pred_label=(S >= th).astype(int), score=np.round(S, 4))
        m = official(name, pred, f"binary S>={th:g}, {json.dumps(flat(p))} (frozen, tuneAll)")
        St, _ = scoresOf(tabTrain, variant, p)
        trF1 = f1Of(yTrain, St >= th)
        engineState[name] = {"variant": variant, "params": p, "cfg": cfg, "S": S, "E": E, "rows": rows,
                             "grid": grid, "ref": ref}
        frozen[name] = cfg
        w = p["weights"]
        register += [[name, "w_T, w_G, w_M, w_C", "step 0.05" + ("" if cAvailable else ", w_C fixed 0.15 (C missing)"),
                      "/".join(f"{w[k]:g}" for k in FEATURES), m["f1"]]]
        if "sigmaSiteM" in p:
            register.append([name, "sigma_site point/property/large (m)", "{3,5,10}/{10,20,30}/{30,50,75}",
                             "/".join(f"{p['sigmaSiteM'][k]:g}" for k in CLASS_ORDER), m["f1"]])
        else:
            register.append([name, "fixed sigma (m)", "{10, 25, 50, 100}", p["fixedSigmaM"], m["f1"]])
        if "kappa" in p:
            register.append([name, "kappa", "{2, 3, 4}", p["kappa"], m["f1"]])
        register.append([name, "lambda (days)", "{3, 5, 7, 10, 14}", p["lambdaDays"], m["f1"]])
        if "rho" in p:
            register.append([name, "rho", "{0.25, 0.5, 0.75}", p["rho"], m["f1"]])
        register.append([name, "binary threshold", "0.01-0.99 step 0.01", th, m["f1"]])
        addSummary(name, m, len(rows), len(grid), smp, trF1)
        print(f"        engine check: max |S_vectorised - S_engine| = {diff:.1e}")

    # ---- stage 2: three-way thresholds and E_min ----
    print("\nStage 2 (three-way, deferral <= 20%):")
    threeWay = []
    for name, st in engineState.items():
        grid = (0.0,) if not st["variant"]["renormalise"] else E_MIN_GRID   # A4: no coverage deferral
        rows = []
        for e in grid:
            try:
                r = chooseThresholds(st["S"], st["E"], yVal, eMin=e, beta=BETA)
            except ValueError:
                continue
            rows.append(r)
        pd.DataFrame(rows).round(4).to_csv(os.path.join(TUNE_DIR, f"{name.lower()}ThreeWay.csv"), index=False, encoding=ENC)
        r = sorted(rows, key=lambda r: (-round(r["autoF1"], 12), r["deferralRate"], abs(r["eMin"] - 0.5)))[0]
        st["cfg"].update(eMin=r["eMin"], thetaLow=r["thetaLow"], thetaHigh=r["thetaHigh"], beta=BETA)
        threeWay.append({"method": name, "eMin": r["eMin"], "thetaLow": r["thetaLow"], "thetaHigh": r["thetaHigh"],
                         "deferralRate": round(r["deferralRate"], 4), "nDeferred": r["nDeferred"],
                         "autoPrecision": round(r["autoPrecision"], 4), "autoRecall": round(r["autoRecall"], 4),
                         "autoF1": round(r["autoF1"], 4), "deferredDuplicates": r["deferredPositives"]})
        auto = (st["S"] >= r["thetaHigh"]) & (st["E"] >= r["eMin"])
        pred = val[["pair_id"]].assign(pred_label=auto.astype(int), score=np.round(st["S"], 4))
        mm = evaluate(pred, split="val", method=f"{name}-f (frozen, auto merges only)")
        log(mm, f"thetaLow={r['thetaLow']:g} thetaHigh={r['thetaHigh']:g} eMin={r['eMin']:g} beta={BETA:g}; "
                f"deferred {r['deferralRate']:.1%} counted as not merged (frozen, tuneAll)")
        register += [[name, "E_min", "{0.4, 0.5, 0.6}" if st["variant"]["renormalise"] else "not used (A4)",
                      r["eMin"], r["autoF1"]],
                     [name, "theta_low / theta_high", "0.01 grid, deferral <= 20%",
                      f"{r['thetaLow']:g} / {r['thetaHigh']:g}", r["autoF1"]]]
        print(f"  {name:3s} E_min {r['eMin']:g}, theta {r['thetaLow']:g} / {r['thetaHigh']:g}: deferred "
              f"{r['nDeferred']} ({r['deferralRate']:.1%}), auto P {r['autoPrecision']:.3f} R {r['autoRecall']:.3f} "
              f"F1 {r['autoF1']:.3f}")

    # ---- stage 3: phi on the val stream (P) ----
    print("\nStage 3 (incident clusters, B-cubed F1 on the val stream):")
    cfgP = engineState["P"]["cfg"]
    eng = buildEngine(cfgP, lexicon, trainReps.values())
    truth = truthOf(val, key)
    streamReps = reportsOf(val)
    stream = sorted(streamReps.values(), key=lambda r: (r.reportedAt, r.reportId))
    phiRows = []
    for phi in PHI_GRID:
        store = ClusterStore(eng.compare, cfgP["thetaLow"], cfgP["thetaHigh"], eMin=cfgP["eMin"], phi=phi,
                             lam=cfgP["lambdaDays"])
        assign = {r.reportId: store.process(r).clusterId for r in stream}
        bp, br, bf = bcubed(assign, truth)
        phiRows.append({"phi": phi, "bcubedP": round(bp, 4), "bcubedR": round(br, 4), "bcubedF1": round(bf, 4),
                        "clusters": len(set(assign.values())), "trueIncidents": len(set(truth.values())),
                        "meanComparisons": round(store.comparisons / len(stream), 3)})
        print(f"  phi {phi:g}: B-cubed P {bp:.3f} R {br:.3f} F1 {bf:.3f}, clusters {len(set(assign.values()))} "
              f"(true {len(set(truth.values()))})")
    pd.DataFrame(phiRows).to_csv(os.path.join(TUNE_DIR, "phiGrid.csv"), index=False, encoding=ENC)
    bestPhi = sorted(phiRows, key=lambda r: (-r["bcubedF1"], abs(r["phi"] - 0.5)))[0]
    cfgP["phi"] = bestPhi["phi"]
    register.append(["P", "phi", "{0.3, 0.5, 0.7}", bestPhi["phi"], bestPhi["bcubedF1"]])

    # ---- sensitivity (reported, not used to choose) ----
    print("\nSensitivity (not used for any choice):")
    stP = engineState["P"]
    for a0 in SENS_A0:
        S, _ = scoresOf(tabVal, stP["variant"], stP["params"], a0=a0)
        f1, _, _ = f1Matrix(yVal, S[None, :])
        sens.append({"check": "a0 (m)", "value": a0, "valF1AtFrozenThreshold": round(f1Of(yVal, S >= cfgP["binaryThreshold"]), 4),
                     "valF1BestThreshold": round(float(f1[0].max()), 4)})
    for b in SENS_BETA:
        r = chooseThresholds(stP["S"], stP["E"], yVal, eMin=cfgP["eMin"], beta=b)
        sens.append({"check": "beta", "value": b, "thetaLow": r["thetaLow"], "thetaHigh": r["thetaHigh"],
                     "deferralRate": round(r["deferralRate"], 4), "autoPrecision": round(r["autoPrecision"], 4),
                     "autoF1": round(r["autoF1"], 4)})
    for s in sens:
        print("  " + ", ".join(f"{k} {v}" for k, v in s.items()))
    if not args.skipFullGrid:
        full = evalEngineTrials(tabVal, yVal, stP["variant"], stP["grid"])
        fb = max(r["f1"] for r in full)
        nTop = sum(1 for r in full if abs(r["f1"] - fb) < 1e-12)
        sens.append({"check": "P full grid (unequal budget)", "value": len(full), "valF1BestThreshold": round(fb, 4),
                     "settingsAtBest": nTop})
        print(f"  P on the FULL grid ({len(full)} settings): best val F1 {fb:.3f} ({nTop} settings tie); "
              f"with the {args.budget}-trial budget: {max(r['f1'] for r in stP['rows']):.3f}")
    pd.DataFrame(sens).to_csv(os.path.join(TUNE_DIR, "sensitivity.csv"), index=False, encoding=ENC)

    # ---- write the register and the frozen config ----
    reg = pd.DataFrame(register, columns=["method", "parameter", "gridSearched", "selectedValue", "validationF1"])
    reg["validationF1"] = reg.validationF1.astype(float).round(4)
    reg["commitId"] = ""   # fill in after committing (Appendix D)
    reg.to_csv(os.path.join(TUNE_DIR, "parameterRegister.csv"), index=False, encoding=ENC)
    pd.DataFrame(summary).to_csv(os.path.join(TUNE_DIR, "summary.csv"), index=False, encoding=ENC)
    pd.DataFrame(threeWay).to_csv(os.path.join(TUNE_DIR, "threeWaySummary.csv"), index=False, encoding=ENC)
    for name in ENGINE_VARIANTS:
        frozen[name] = engineState[name]["cfg"]
    frozen["A5"] = {"sameAs": "P", "clusters": False, "blocking": False,
                    "note": "pairwise decisions with P's frozen values; no parameter of its own"}
    out = {"frozen": datetime.now().isoformat(timespec="seconds"), "engineVersion": engine.__version__,
           "tunedOn": "val", "testSplitRead": False,
           "split": {"seed": manifest["seed"], "ratios": manifest["ratios"], "splits": manifest["splits"],
                     "testSha256": manifest["testSha256"]},
           "protocol": {"budgetPerMethod": args.budget, "samplingSeed": SEED,
                        "objective": "stage 1 binary val F1; stage 2 auto F1 with deferral <= beta; stage 3 B-cubed F1",
                        "tieBreak": "closest to reference setting (Table 3.4 initial values), then higher threshold",
                        "thresholdGrid": "0.01-0.99 step 0.01 (B3: 99 points min-max of W)",
                        "wCFixed": None if cAvailable else DEFAULT_WEIGHTS["C"],
                        "fixedByDesign": {"defaultAccuracyM": DEFAULT_ACCURACY_M, "beta": BETA}},
           "methods": frozen, "valResults": summary, "threeWay": threeWay, "phiGrid": phiRows,
           "commitId": None}
    with open(FROZEN_CONFIG, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print(f"\nFrozen: config/frozenParams.json   Register: experiments/results/tuning/parameterRegister.csv")
    print(f"Done in {time.time() - t0:.0f} s. From now on, the test split is run once with these values only.")


if __name__ == "__main__":
    main()

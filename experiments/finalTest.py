"""
DengueFusion - Weeks 17-18: the FINAL test run. Every method is run ONCE on the sealed test split
with the values in config/frozenParams.json only (Section 3.7.4 / 3.9). Nothing is tuned here.

Methods (Table 3.13):
  B1 distance + days   B2 TF-IDF text   B3 Fellegi-Sunter   B4 linear weighted sum
  P  G-MSTEF (full)    A1 no CCN        A2 fixed sigma      A3 no status reset   A4 no gates / coverage
  Stream (module g): P's incident clusters on the test stream (blocking on), and
  A5 = P with pairwise decisions only (no clusters, no blocking) -> B-cubed, comparisons, time.

What it reads
  config/frozenParams.json       the ONLY source of parameters (B1-B4, P, A1-A4, phi)
  train.csv                      only to fit the same IDFs (CCN, TF-IDF) and the B3 EM as in tuning
                                 (EM is deterministic: its match share is checked against the frozen value)
  testSealed/test.csv            the sealed test pairs (SHA-256 checked against the split manifest
                                 AND against the hash stored in frozenParams.json)
  answer_key.csv                 labels, pair types, site ids

What it writes (experiments/results/final/)
  finalRunManifest.json          when, which frozen config (SHA-256), test hash, engine version, results
  mainResults.csv                Table 4.x: P, R, F1, Accuracy, TP/FP/FN/TN, ms per pair, every method
  threeWayResults.csv            P, A1-A4 at their frozen theta_low / theta_high / E_min
  clusterResults.csv             B-cubed P/R/F1, clusters, inspections avoided, wrong merges, time, comparisons
  statTests.csv                  P vs every other method: F1 difference, 95% bootstrap CI (1000 resamples,
                                 pair-level and incident-level), McNemar exact p-value
  hypotheses.csv                 H1-H5 with the evidence and "supported / not supported / not testable"
  byPairType.csv, byLanguagePair.csv   subgroup F1 / predicted-duplicate rate for every method
  precisionDeferral.csv          P vs A4: best auto F1 (and its precision) at each deferral level (H5, descriptive)
  testPredictions.csv            one row per test pair: label, type, every method's prediction and score
  pDecisions.csv                 P's three-way decision and reason for every test pair
  errorsP.csv                    every FP / FN of P (binary) with evidence, gates and an empty causeCategory
                                 column to fill by hand (error analysis, Section 3.9.3)
  streamTest.csv                 per report of the test stream (P, blocking on)
  summary.md                     the same numbers as text, for the thesis
It also appends one "FINAL" row per method to experiments/results/resultsLog.csv and one line per
method to testUnsealLog.txt (via evaluate.py).

The test set is used ONCE: a second run is refused. --rerun "reason" runs again (e.g. after a crash) and
logs the reason in experiments/results/final/rerunLog.txt; the frozen config must be unchanged.

Run from the repo root (C:\\denguefusion), after tuneAll.py:
  python experiments\\finalTest.py
  python experiments\\finalTest.py --rerun "first run crashed at B3"
Options: --bootstrap 1000 --seed 42
"""
import argparse, hashlib, json, math, os, sys, time
from datetime import datetime

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "experiments"))
sys.path.insert(0, os.path.join(ROOT, "baselines"))
from evaluate import evaluate, log, checkSeal, RESULTS_DIR, DEFAULT_SPLITS, DEFAULT_KEY, FROZEN_CONFIG  # noqa: E402
from runEngine import reportsOf, DEFAULT_LEXICON  # noqa: E402
from simulateStream import truthOf, blockingRecall  # noqa: E402
import b1DistanceTime as b1  # noqa: E402
import b2TextTfidf as b2  # noqa: E402
import b3FellegiSunter as b3  # noqa: E402
import b4LinearSum as b4  # noqa: E402
import engine  # noqa: E402
from engine.ccn import Ccn  # noqa: E402
from engine.cluster import ClusterStore, bcubed  # noqa: E402
from engine.config import buildEngine, ENGINE_METHODS  # noqa: E402
from engine.decision import decide, threeWayMetrics, DUPLICATE  # noqa: E402
from engine.lexicon import Lexicon  # noqa: E402
from engine.temporal import isStatusReset  # noqa: E402

ENC = "utf-8-sig"
FINAL_DIR = os.path.join(RESULTS_DIR, "final")
MANIFEST = os.path.join(FINAL_DIR, "finalRunManifest.json")
BINARY_METHODS = ("B1", "B2", "B3", "B4") + ENGINE_METHODS          # 9 pairwise methods
DEFERRAL_LEVELS = (0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30)
LOW_ACCURACY_M = 20.0                                                 # "low-accuracy GPS" pair: max accuracy > 20 m
DESCRIPTION = {"B1": "distance + days thresholds", "B2": "TF-IDF text cosine", "B3": "Fellegi-Sunter (EM)",
               "B4": "linear weighted sum (fixed radius, window)", "P": "G-MSTEF (full)",
               "A1": "P without CCN (TF-IDF text)", "A2": "P with fixed sigma", "A3": "P without status reset",
               "A4": "P without gates and coverage (linear, score-band defer)"}


# ---- statistics (pure functions, unit-tested in tests/testFinalTest.py) -------------------------
def counts(y, p):
    y, p = np.asarray(y, bool), np.asarray(p, bool)
    return int((y & p).sum()), int((~y & p).sum()), int((y & ~p).sum()), int((~y & ~p).sum())


def prf(y, p):
    tp, fp, fn, _ = counts(y, p)
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    return prec, rec, (2 * tp / (2 * tp + fp + fn) if tp else 0.0)


def f1Rows(y, P):
    """F1 for every row of a (k x n) prediction matrix against labels (k x n or n)."""
    y, P = np.asarray(y, bool), np.asarray(P, bool)
    tp = (y & P).sum(-1); fp = (~y & P).sum(-1); fn = (y & ~P).sum(-1)
    return np.where(tp > 0, 2 * tp / np.maximum(2 * tp + fp + fn, 1), 0.0)


def bootstrapF1Diff(y, pA, pB, n=1000, seed=42, groups=None):
    """Paired bootstrap of F1(A) - F1(B). groups=None: resample pairs; else resample whole groups
    (incidents), keeping all their pairs. Returns (observed diff, low, high) of the 95% percentile CI."""
    y, pA, pB = (np.asarray(v, bool) for v in (y, pA, pB))
    rng = np.random.default_rng(seed)
    obs = float(f1Rows(y, pA) - f1Rows(y, pB))
    if groups is None:
        idx = rng.integers(0, len(y), size=(n, len(y)))
        d = f1Rows(y[idx], pA[idx]) - f1Rows(y[idx], pB[idx])
    else:
        groups = np.asarray(groups)
        uniq = np.unique(groups)
        members = [np.flatnonzero(groups == g) for g in uniq]
        d = np.empty(n)
        for i in range(n):
            pick = rng.integers(0, len(uniq), size=len(uniq))
            ix = np.concatenate([members[j] for j in pick])
            d[i] = f1Rows(y[ix], pA[ix]) - f1Rows(y[ix], pB[ix])
    lo, hi = np.percentile(d, [2.5, 97.5])
    return obs, float(lo), float(hi)


def mcnemar(y, pA, pB):
    """Exact McNemar test (two-sided binomial on the discordant pairs).
    b = A right and B wrong, c = A wrong and B right. Returns (b, c, p-value)."""
    y, pA, pB = (np.asarray(v, bool) for v in (y, pA, pB))
    okA, okB = pA == y, pB == y
    b, c = int((okA & ~okB).sum()), int((~okA & okB).sum())
    n = b + c
    if n == 0:
        return b, c, 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return b, c, min(1.0, 2 * tail)


def averagePrecision(y, s):
    """Threshold-free ranking quality (area under the precision-recall curve, step-wise)."""
    y, s = np.asarray(y, bool), np.asarray(s, float)
    if y.sum() == 0:
        return float("nan")
    order = np.argsort(-s, kind="mergesort")
    y, s = y[order], s[order]
    tp = np.cumsum(y)
    last = np.r_[s[1:] != s[:-1], True]        # evaluate only at distinct score values (ties together)
    prec = tp[last] / (np.flatnonzero(last) + 1)
    rec = tp[last] / y.sum()
    return float(np.sum(np.diff(np.r_[0.0, rec]) * prec))


def components(nodes, edges):
    """Connected components (union-find): dict node -> component label."""
    parent = {n: n for n in nodes}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in edges:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    return {n: find(n) for n in nodes}


def deferralEnvelope(S, E, y, eMins, levels=DEFERRAL_LEVELS, grid=None):
    """For each deferral level: the best automatic F1 (and its precision) over all theta_low <= theta_high
    on a 0.01 grid and the given E_min values, with deferral <= level. Descriptive only (never used to choose)."""
    S, E, y = np.asarray(S, float), np.asarray(E, float), np.asarray(y, bool)
    grid = np.round(np.arange(0.01, 1.0, 0.01), 2) if grid is None else np.asarray(grid)
    lo, hi = np.meshgrid(grid, grid, indexing="ij")
    keep = lo <= hi
    lo, hi = lo[keep], hi[keep]
    rows = []
    for e in eMins:
        lowE = E < e
        dup = ~lowE[None, :] & (S[None, :] >= hi[:, None])
        non = ~lowE[None, :] & (S[None, :] < lo[:, None])
        defer = ~(dup | non)
        tp = (dup & y).sum(1); fp = (dup & ~y).sum(1); fn = (non & y).sum(1)
        f1 = np.where(tp > 0, 2 * tp / np.maximum(2 * tp + fp + fn, 1), 0.0)
        prec = np.where(tp + fp > 0, tp / np.maximum(tp + fp, 1), 0.0)
        rows.append((e, defer.mean(1), f1, prec, lo, hi))
    out = []
    for lev in levels:
        best = None
        for e, rate, f1, prec, l_, h_ in rows:
            ok = np.flatnonzero(rate <= lev + 1e-12)
            if len(ok) == 0:
                continue
            j = ok[np.lexsort((rate[ok], -f1[ok]))[0]]
            cand = (f1[j], -rate[j], e, prec[j], rate[j], l_[j], h_[j])
            if best is None or cand[:2] > best[:2]:
                best = cand
        if best is None:
            out.append({"deferralLevel": lev, "autoF1": None, "autoPrecision": None, "deferralRate": None,
                        "eMin": None, "thetaLow": None, "thetaHigh": None})
        else:
            f1, _, e, prec, rate, l_, h_ = best
            out.append({"deferralLevel": lev, "autoF1": round(float(f1), 4), "autoPrecision": round(float(prec), 4),
                        "deferralRate": round(float(rate), 4), "eMin": e, "thetaLow": float(l_), "thetaHigh": float(h_)})
    return out


# ---- guards ----------------------------------------------------------------------------------
def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def guard(args):
    if not os.path.exists(FROZEN_CONFIG):
        raise SystemExit("config/frozenParams.json not found: run experiments\\tuneAll.py first (weeks 13-14).")
    cfgHash = sha256(FROZEN_CONFIG)
    with open(FROZEN_CONFIG, encoding="utf-8") as f:
        cfg = json.load(f)
    if cfg.get("tunedOn") != "val" or cfg.get("testSplitRead"):
        raise SystemExit("frozenParams.json does not say it was tuned on val without reading test. Stop.")
    checkSeal(args.splits)                                           # test.csv unchanged since the split
    testPath = os.path.join(args.splits, "testSealed", "test.csv")
    if sha256(testPath) != cfg["split"]["testSha256"]:
        raise SystemExit("test.csv is not the test split that frozenParams.json was frozen against. Stop.")
    if os.path.exists(MANIFEST):
        with open(MANIFEST, encoding="utf-8") as f:
            prev = json.load(f)
        if not args.rerun:
            raise SystemExit(f"The final test run was already done on {prev['ranAt']} "
                             f"(experiments/results/final/). The test set is used once. "
                             f"Use --rerun \"reason\" only if that run failed or was lost.")
        if prev["frozenConfigSha256"] != cfgHash:
            raise SystemExit("frozenParams.json changed after the first final run. A re-run would be a second "
                             "look at test with new parameters: refused.")
        with open(os.path.join(FINAL_DIR, "rerunLog.txt"), "a", encoding="utf-8") as f:
            f.write(f"{datetime.now().isoformat(timespec='seconds')}  re-run, same frozen config: {args.rerun}\n")
    return cfg, cfgHash


# ---- method runners: each returns (scores, predictions, seconds) --------------------------------
def runBaselines(cfg, train, test, splitsDir):
    out = {}
    M = cfg["methods"]
    t0 = time.perf_counter()
    p = M["B1"]
    pr = b1.predict(test, p["distance_m"], p["days"])
    out["B1"] = (pr.score.to_numpy(), pr.pred_label.to_numpy(), time.perf_counter() - t0)

    texts = b2.trainTexts(splitsDir)
    t0 = time.perf_counter()
    p = M["B2"]
    model = b2.TfIdf().fit(texts, p["ngramMin"], p["ngramMax"])
    s = b2.scores(model, test)
    out["B2"] = (s, (s >= p["threshold"]).astype(int), time.perf_counter() - t0)

    t0 = time.perf_counter()
    p = M["B3"]
    model = b2.TfIdf().fit(texts, p["ngramMin"], p["ngramMax"])
    lvTrain, nLevels = b3.levels(train, model)
    lam, m, u = b3.runEm(lvTrain, nLevels)
    if abs(round(float(lam), 4) - p["emMatchShare"]) > 1e-4:
        raise SystemExit(f"B3: EM on train gives match share {lam:.4f}, frozen {p['emMatchShare']}: the train "
                         "split or the code changed after the freeze. Stop.")
    lv, _ = b3.levels(test, model)
    w = b3.weights(lv, m, u)
    out["B3"] = (w, (w >= p["threshold"]).astype(int), time.perf_counter() - t0)

    t0 = time.perf_counter()
    p = M["B4"]
    model = b2.TfIdf().fit(texts, p["ngramMin"], p["ngramMax"])
    s = b4.combine(b4.features(test, model, p["radiusM"], p["windowDays"]), p["weights"])
    out["B4"] = (s, (s >= p["threshold"]).astype(int), time.perf_counter() - t0)
    return out


def runEngines(cfg, lexicon, trainReps, test, testReps):
    out = {}
    for name in ENGINE_METHODS:
        c = cfg["methods"][name]
        eng = buildEngine(c, lexicon, trainReps.values())
        reps = reportsOf(test) if name != "P" else testReps   # fresh reports: lexicon look-up timed for every method
        t0 = time.perf_counter()
        res = [eng.compare(reps[a], reps[b]) for a, b in zip(test.report_id_a, test.report_id_b)]
        sec = time.perf_counter() - t0
        S = np.array([r.score for r in res]); E = np.array([r.coverage for r in res])
        out[name] = {"S": S, "E": E, "pred": (S >= c["binaryThreshold"]).astype(int), "sec": sec,
                     "results": res, "engine": eng, "cfg": c}
    return out


# ---- main ------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--splits", default=DEFAULT_SPLITS)
    ap.add_argument("--lexicon", default=DEFAULT_LEXICON)
    ap.add_argument("--bootstrap", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--rerun", default=None, help="reason for running the final test again (logged)")
    args = ap.parse_args()
    cfg, cfgHash = guard(args)
    os.makedirs(FINAL_DIR, exist_ok=True)
    t00 = time.time()

    train = pd.read_csv(os.path.join(args.splits, "train.csv"), encoding=ENC)
    test = pd.read_csv(os.path.join(args.splits, "testSealed", "test.csv"), encoding=ENC)
    key = pd.read_csv(DEFAULT_KEY, encoding=ENC)
    lab = test[["pair_id", "report_id_a", "report_id_b", "incident_id", "language_a", "language_b",
                "description_a", "description_b", "distance_m", "days_apart"]].merge(
        key[["pair_id", "true_label", "pair_type"]], on="pair_id", how="left")
    if lab.true_label.isna().any():
        raise SystemExit("some test pairs have no label in answer_key.csv")
    y = lab.true_label.to_numpy(int)
    lab["languagePair"] = ["-".join(sorted((a, b))) for a, b in zip(lab.language_a, lab.language_b)]
    cross = (lab.language_a != lab.language_b).to_numpy()
    print(f"FINAL TEST RUN: {len(test)} test pairs ({int(y.sum())} duplicates), {lab.incident_id.nunique()} incidents.")
    print(f"Parameters: config/frozenParams.json (frozen {cfg['frozen']}, sha256 {cfgHash[:12]}...). Nothing is tuned.\n")

    # ---- pairwise methods ----
    base = runBaselines(cfg, train, test, args.splits)
    lexicon = Lexicon.load(args.lexicon)
    trainReps, testReps = reportsOf(train), reportsOf(test)
    eng = runEngines(cfg, lexicon, trainReps, test, testReps)
    scores, preds, secs = {}, {}, {}
    for k, (s, p, sec) in base.items():
        scores[k], preds[k], secs[k] = s, p, sec
    for k, v in eng.items():
        scores[k], preds[k], secs[k] = v["S"], v["pred"], v["sec"]

    main_rows = []
    print("Binary mode (one frozen threshold per method):")
    for k in BINARY_METHODS:
        pred = test[["pair_id"]].assign(pred_label=preds[k], score=np.round(scores[k], 4))
        m = evaluate(pred, split="test", unsealTest=True, method=f"{k} FINAL")
        log(m, "FINAL test run, frozen params (finalTest.py)")
        main_rows.append({"method": k, "description": DESCRIPTION[k], "n": m["n"],
                          "precision": round(m["precision"], 4), "recall": round(m["recall"], 4),
                          "f1": round(m["f1"], 4), "accuracy": round(m["accuracy"], 4),
                          "tp": m["tp"], "fp": m["fp"], "fn": m["fn"], "tn": m["tn"],
                          "msPerPair": round(1000 * secs[k] / len(test), 3),
                          "valF1": next((r["valF1"] for r in cfg["valResults"] if r["method"] == k), None)})
        print(f"  {k:3s} P {m['precision']:.3f}  R {m['recall']:.3f}  F1 {m['f1']:.3f}  Acc {m['accuracy']:.3f}  "
              f"(TP {m['tp']} FP {m['fp']} FN {m['fn']} TN {m['tn']}; val F1 {main_rows[-1]['valF1']})")
    mainDf = pd.DataFrame(main_rows)
    mainDf.to_csv(os.path.join(FINAL_DIR, "mainResults.csv"), index=False, encoding=ENC)

    # ---- three-way mode (P, A1-A4) at frozen thresholds ----
    print("\nThree-way mode (frozen theta_low / theta_high / E_min):")
    tw = []
    for k in ENGINE_METHODS:
        c = eng[k]["cfg"]
        r = threeWayMetrics(eng[k]["S"], eng[k]["E"], y, c["thetaLow"], c["thetaHigh"], c["eMin"])
        tw.append({"method": k, "eMin": c["eMin"], "thetaLow": c["thetaLow"], "thetaHigh": c["thetaHigh"],
                   "nAuto": r["nAuto"], "nDeferred": r["nDeferred"], "deferralRate": round(r["deferralRate"], 4),
                   "deferredLowE": r["nDeferredLowE"], "deferredBand": r["nDeferredBand"],
                   "deferredDuplicates": r["deferredPositives"], "autoPrecision": round(r["autoPrecision"], 4),
                   "autoRecall": round(r["autoRecall"], 4), "autoF1": round(r["autoF1"], 4),
                   "tp": r["tp"], "fp": r["fp"], "fn": r["fn"], "tn": r["tn"]})
        auto = (eng[k]["S"] >= c["thetaHigh"]) & (eng[k]["E"] >= c["eMin"])
        mm = evaluate(test[["pair_id"]].assign(pred_label=auto.astype(int)), split="test", unsealTest=True,
                      method=f"{k}-f FINAL (auto merges only)")
        log(mm, f"FINAL three-way, deferred {r['deferralRate']:.1%} counted as not merged (finalTest.py)")
        print(f"  {k:3s} deferred {r['nDeferred']} ({r['deferralRate']:.1%}), auto P {r['autoPrecision']:.3f} "
              f"R {r['autoRecall']:.3f} F1 {r['autoF1']:.3f}")
    twDf = pd.DataFrame(tw)
    twDf.to_csv(os.path.join(FINAL_DIR, "threeWayResults.csv"), index=False, encoding=ENC)

    # P decisions per pair
    cP = eng["P"]["cfg"]
    dec = [decide(r.score, r.coverage, cP["thetaLow"], cP["thetaHigh"], cP["eMin"]) for r in eng["P"]["results"]]
    pd.DataFrame({"pair_id": test.pair_id, "true_label": y, "pair_type": lab.pair_type,
                  "S": np.round(eng["P"]["S"], 4), "E": np.round(eng["P"]["E"], 4),
                  "decision": [d.label for d in dec], "reason": [d.reason for d in dec],
                  "gatesFired": [",".join(r.triggered) for r in eng["P"]["results"]],
                  "missing": [",".join(r.missing) for r in eng["P"]["results"]]}).to_csv(
        os.path.join(FINAL_DIR, "pDecisions.csv"), index=False, encoding=ENC)

    # ---- clusters: P stream (blocking on / off), oracle PHI, A5 pairwise ----
    print("\nIncident clusters on the test stream (module g):")
    truth = truthOf(test, key)
    stream = sorted(testReps.values(), key=lambda r: (r.reportedAt, r.reportId))
    nReports, nTrue = len(stream), len(set(truth.values()))
    clusterRows, streamOut = [], None

    def wrongMerges(assign):
        """Reports placed in a cluster whose first member is a different true site."""
        first = {}
        for r in stream:
            first.setdefault(assign[r.reportId], truth[r.reportId])
        return sum(1 for r in stream if truth[r.reportId] != first[assign[r.reportId]])

    for label, blocking, policy in (("P stream (blocking on)", True, "new"),
                                    ("P stream, no blocking", False, "new"),
                                    ("P stream, oracle PHI for deferrals", True, "oracle")):
        store = ClusterStore(eng["P"]["engine"].compare, cP["thetaLow"], cP["thetaHigh"], eMin=cP["eMin"],
                             phi=cP["phi"], lam=cP["lambdaDays"], blocking=blocking)
        resolve = None
        if policy == "oracle":
            def resolve(r, cid, store=store):
                return truth[store.clusters[cid].members[0].reportId] == truth[r.reportId]
        rows, times = [], []
        for r in stream:
            t0 = time.perf_counter()
            a = store.process(r, resolveDeferred=resolve)
            times.append(time.perf_counter() - t0)
            rows.append({"reportId": r.reportId, "reportedAt": r.reportedAt, "trueSite": truth[r.reportId],
                         "clusterId": a.clusterId, "decision": a.decision, "S": round(a.score, 4),
                         "E": round(a.coverage, 4), "fK": round(a.linkFraction, 3), "candidates": a.candidates,
                         "comparisons": a.comparisons, "reason": a.reason})
        df = pd.DataFrame(rows)
        assign = dict(zip(df.reportId, df.clusterId))
        bp, br, bf = bcubed(assign, truth)
        dc = df.decision.value_counts()
        nC = df.clusterId.nunique()
        clusterRows.append({"method": label, "bcubedP": round(bp, 4), "bcubedR": round(br, 4), "bcubedF1": round(bf, 4),
                            "clusters": nC, "trueIncidents": nTrue, "reports": nReports,
                            "inspectionsAvoided": nReports - nC, "wrongMerges": wrongMerges(assign),
                            "duplicate": int(dc.get("Duplicate", 0)), "possible": int(dc.get("Possible Duplicate", 0)),
                            "nonDuplicate": int(dc.get("Non-Duplicate", 0)),
                            "meanComparisons": round(float(df.comparisons.mean()), 3),
                            "maxComparisons": int(df.comparisons.max()),
                            "meanMsPerReport": round(1000 * float(np.mean(times)), 3),
                            "p95MsPerReport": round(1000 * float(np.percentile(times, 95)), 3)})
        if streamOut is None:
            streamOut = df
    # A5: pairwise decisions only -> connected components of the Duplicate pairs (no clusters, no blocking)
    autoDup = [d.label == DUPLICATE for d in dec]
    edges = [(a, b) for a, b, k in zip(test.report_id_a, test.report_id_b, autoDup) if k]
    comp = components(list(truth), edges)
    bp, br, bf = bcubed(comp, truth)
    nC = len(set(comp.values()))
    t5 = secs["P"] / len(test) * 1000
    clusterRows.append({"method": "A5 pairwise (no clusters, no blocking)", "bcubedP": round(bp, 4),
                        "bcubedR": round(br, 4), "bcubedF1": round(bf, 4), "clusters": nC, "trueIncidents": nTrue,
                        "reports": nReports, "inspectionsAvoided": nReports - nC, "wrongMerges": wrongMerges(comp),
                        "duplicate": int(sum(autoDup)), "possible": int(sum(d.deferred for d in dec)),
                        "nonDuplicate": int(sum(d.label == "Non-Duplicate" for d in dec)),
                        "meanComparisons": round(nReports and (nReports - 1) / 2, 3),
                        "maxComparisons": nReports - 1, "meanMsPerReport": round(t5 * (nReports - 1) / 2, 3),
                        "p95MsPerReport": None})
    br_, nPairsTrue = blockingRecall(testReps, truth, cP["lambdaDays"])
    clDf = pd.DataFrame(clusterRows)
    clDf.to_csv(os.path.join(FINAL_DIR, "clusterResults.csv"), index=False, encoding=ENC)
    streamOut.to_csv(os.path.join(FINAL_DIR, "streamTest.csv"), index=False, encoding=ENC)
    for r in clusterRows:
        print(f"  {r['method']:40s} B-cubed P {r['bcubedP']:.3f} R {r['bcubedR']:.3f} F1 {r['bcubedF1']:.3f}; "
              f"clusters {r['clusters']} (true {nTrue}); comparisons/report {r['meanComparisons']}")
    print(f"  Blocking recall: {br_:.3f} of {nPairsTrue} true same-site (later, earlier) report pairs")

    # ---- statistics: P vs every other method ----
    print(f"\nP vs each method: F1 difference, 95% bootstrap CI ({args.bootstrap} resamples), McNemar:")
    groups = lab.incident_id.to_numpy()
    st = []
    for k in BINARY_METHODS:
        if k == "P":
            continue
        d, lo, hi = bootstrapF1Diff(y, preds["P"], preds[k], args.bootstrap, args.seed)
        _, glo, ghi = bootstrapF1Diff(y, preds["P"], preds[k], args.bootstrap, args.seed, groups=groups)
        b, c, pv = mcnemar(y, preds["P"], preds[k])
        st.append({"comparison": f"P vs {k}", "f1P": round(prf(y, preds["P"])[2], 4),
                   "f1Other": round(prf(y, preds[k])[2], 4), "f1Diff": round(d, 4),
                   "ciLow": round(lo, 4), "ciHigh": round(hi, 4), "ciExcludesZero": bool(lo > 0 or hi < 0),
                   "incidentCiLow": round(glo, 4), "incidentCiHigh": round(ghi, 4),
                   "mcnemarPRightOtherWrong": b, "mcnemarPWrongOtherRight": c, "mcnemarP": round(pv, 4)})
        print(f"  P vs {k:3s} dF1 {d:+.3f} [{lo:+.3f}, {hi:+.3f}] (incident-level [{glo:+.3f}, {ghi:+.3f}]); "
              f"McNemar b={b} c={c} p={pv:.3f}")
    stDf = pd.DataFrame(st)
    stDf.to_csv(os.path.join(FINAL_DIR, "statTests.csv"), index=False, encoding=ENC)

    # ---- subgroups ----
    sub = []
    for col, name in (("pair_type", "byPairType"), ("languagePair", "byLanguagePair")):
        rows = []
        for g, idx in lab.groupby(col).groups.items():
            ix = np.asarray(list(idx))
            for k in BINARY_METHODS:
                pr_, rc_, f_ = prf(y[ix], preds[k][ix])
                rows.append({col: g, "method": k, "n": len(ix), "duplicates": int(y[ix].sum()),
                             "predictedDupRate": round(float(preds[k][ix].mean()), 4),
                             "precision": round(pr_, 4), "recall": round(rc_, 4), "f1": round(f_, 4)})
        pd.DataFrame(rows).to_csv(os.path.join(FINAL_DIR, f"{name}.csv"), index=False, encoding=ENC)
        sub.append(pd.DataFrame(rows))

    # ---- hypotheses ----
    def stat(k):
        return stDf[stDf.comparison == f"P vs {k}"].iloc[0]

    def verdict(row):
        if row["ciLow"] > 0:
            extra = "" if row["incidentCiLow"] > 0 else "; incident-level CI includes 0, so report it with care"
            return "supported (CI of the F1 difference > 0" + extra + ")"
        if row["ciHigh"] < 0:
            return "contradicted (CI < 0)"
        return "not supported (CI includes 0)"

    hyp = []
    # H1: CCN-only (T) vs B2 on cross-language pairs, threshold-free; plus P vs A1
    tP = np.array([r.evidence["T"].score if "T" in r.evidence else 0.0 for r in eng["P"]["results"]])
    if cross.sum() and y[cross].sum():
        apT, apB2 = averagePrecision(y[cross], tP[cross]), averagePrecision(y[cross], scores["B2"][cross])
        f1B2x = prf(y[cross], preds["B2"][cross])[2]
        f1Px, f1A1x = prf(y[cross], preds["P"][cross])[2], prf(y[cross], preds["A1"][cross])[2]
        hyp.append({"hypothesis": "H1", "test": "CCN text alone vs B2 on cross-language pairs",
                    "evidence": f"{int(cross.sum())} cross-language pairs; average precision (threshold-free) "
                                f"CCN T {apT:.3f} vs B2 {apB2:.3f}; B2 frozen F1 there {f1B2x:.3f}; "
                                f"P {f1Px:.3f} vs A1 {f1A1x:.3f}. P vs A1 overall dF1 {stat('A1')['f1Diff']:+.3f} "
                                f"[{stat('A1')['ciLow']:+.3f}, {stat('A1')['ciHigh']:+.3f}]",
                    "result": ("CCN ranks cross-language pairs better" if apT > apB2 else "CCN not better")
                              + "; P vs A1: " + verdict(stat("A1")),
                    "note": "CCN-only has no frozen threshold (it was not tuned), so H1 uses the threshold-free "
                            "average precision; nothing is tuned on test"})
    else:
        hyp.append({"hypothesis": "H1", "test": "CCN vs B2 on cross-language pairs", "evidence": "no cross-language "
                    "duplicates in test", "result": "not testable", "note": ""})
    # H2: P vs A2 overall and on low-accuracy pairs
    acc = [max(testReps[a].accuracyM or 0, testReps[b].accuracyM or 0)
           if (testReps[a].accuracyM is not None or testReps[b].accuracyM is not None) else np.nan
           for a, b in zip(test.report_id_a, test.report_id_b)]
    acc = np.array(acc, float)
    low = acc > LOW_ACCURACY_M
    lowTxt = (f"low-accuracy pairs (> {LOW_ACCURACY_M:g} m): {int(low.sum())}, F1 P "
              f"{prf(y[low], preds['P'][low])[2]:.3f} vs A2 {prf(y[low], preds['A2'][low])[2]:.3f}"
              if low.sum() else "no GPS accuracy column in the data: low-accuracy subset not available")
    hyp.append({"hypothesis": "H2", "test": "P vs A2 (adaptive vs fixed spatial kernel)",
                "evidence": f"overall dF1 {stat('A2')['f1Diff']:+.3f} [{stat('A2')['ciLow']:+.3f}, "
                            f"{stat('A2')['ciHigh']:+.3f}], McNemar p {stat('A2')['mcnemarP']:.3f}; {lowTxt}",
                "result": verdict(stat("A2")), "note": "" if low.sum() else "dummy data: every accuracy = a_0"})
    # H3: P vs A3, FP rate on recurrence pairs
    rec = np.array([isStatusReset(*sorted((testReps[a], testReps[b]), key=lambda r: r.reportedAt))
                    if testReps[a].reportedAt and testReps[b].reportedAt else False
                    for a, b in zip(test.report_id_a, test.report_id_b)])
    recNeg = rec & (y == 0)
    if recNeg.sum():
        fpP, fpA3 = preds["P"][recNeg].mean(), preds["A3"][recNeg].mean()
        h3e = f"{int(recNeg.sum())} recurrence non-duplicates: FP rate P {fpP:.3f} vs A3 {fpA3:.3f}; "
        h3r = ("FP rate lower with reset" if fpP < fpA3 else "FP rate not lower") + "; overall: " + verdict(stat("A3"))
    else:
        h3e, h3r = "no recurrence pairs (no status / closed_at columns): ", "not testable on this data"
    hyp.append({"hypothesis": "H3", "test": "P vs A3 (status-aware reset)",
                "evidence": h3e + f"overall dF1 {stat('A3')['f1Diff']:+.3f} [{stat('A3')['ciLow']:+.3f}, "
                                  f"{stat('A3')['ciHigh']:+.3f}]", "result": h3r, "note": ""})
    # H4: P vs B4 and B3 (central)
    v4, v3 = verdict(stat("B4")), verdict(stat("B3"))
    both = stat("B4")["ciLow"] > 0 and stat("B3")["ciLow"] > 0
    hyp.append({"hypothesis": "H4", "test": "P vs B4 and P vs B3 (same features)",
                "evidence": f"vs B4 dF1 {stat('B4')['f1Diff']:+.3f} [{stat('B4')['ciLow']:+.3f}, {stat('B4')['ciHigh']:+.3f}] "
                            f"McNemar p {stat('B4')['mcnemarP']:.3f}; vs B3 dF1 {stat('B3')['f1Diff']:+.3f} "
                            f"[{stat('B3')['ciLow']:+.3f}, {stat('B3')['ciHigh']:+.3f}] McNemar p {stat('B3')['mcnemarP']:.3f}",
                "result": ("supported" if both else "not supported") + f" (B4: {v4}; B3: {v3})",
                "note": "needs both CIs above 0"})
    # H5: P vs A4 at equal deferral
    envP = deferralEnvelope(eng["P"]["S"], eng["P"]["E"], y, sorted({0.4, 0.5, 0.6, cP["eMin"]}))
    envA4 = deferralEnvelope(eng["A4"]["S"], eng["A4"]["E"], y, [0.0])
    pdRows = [{"method": "P", **r} for r in envP] + [{"method": "A4", **r} for r in envA4]
    pd.DataFrame(pdRows).to_csv(os.path.join(FINAL_DIR, "precisionDeferral.csv"), index=False, encoding=ENC)
    twP, twA4 = twDf[twDf.method == "P"].iloc[0], twDf[twDf.method == "A4"].iloc[0]
    at = [(a["deferralLevel"], a["autoPrecision"], b_["autoPrecision"]) for a, b_ in zip(envP, envA4)
          if a["autoPrecision"] is not None and b_["autoPrecision"] is not None]
    hyp.append({"hypothesis": "H5", "test": "P vs A4: precision of automatic decisions at equal deferral",
                "evidence": f"frozen points: P defers {twP['deferralRate']:.1%}, auto precision {twP['autoPrecision']:.3f}; "
                            f"A4 defers {twA4['deferralRate']:.1%}, auto precision {twA4['autoPrecision']:.3f}. Envelope "
                            + "; ".join(f"{lv:.0%}: P {a:.3f} / A4 {b_:.3f}" for lv, a, b_ in at),
                "result": ("P higher or equal at every level" if all(a >= b_ for _, a, b_ in at) else "mixed"),
                "note": "envelope = best over the theta grid at each deferral level, on test: descriptive curve "
                        "(Section 3.9.3), not used to choose anything; the headline numbers are the frozen points"})
    hypDf = pd.DataFrame(hyp)
    hypDf.to_csv(os.path.join(FINAL_DIR, "hypotheses.csv"), index=False, encoding=ENC)

    # ---- per-pair predictions and P's errors ----
    wide = lab[["pair_id", "true_label", "pair_type", "languagePair", "incident_id"]].copy()
    for k in BINARY_METHODS:
        wide[f"pred_{k}"] = preds[k]
        wide[f"score_{k}"] = np.round(scores[k], 4)
    wide["E_P"] = np.round(eng["P"]["E"], 4)
    wide.to_csv(os.path.join(FINAL_DIR, "testPredictions.csv"), index=False, encoding=ENC)
    err = []
    for i, r in enumerate(eng["P"]["results"]):
        if preds["P"][i] == y[i]:
            continue
        ev = r.evidence
        err.append({"pair_id": lab.pair_id[i], "error": "false positive" if preds["P"][i] else "false negative",
                    "pair_type": lab.pair_type[i], "languagePair": lab.languagePair[i],
                    "S": round(r.score, 4), "E": round(r.coverage, 4), "decision": dec[i].label,
                    **{f"{f}": (round(ev[f].score, 4) if f in ev and ev[f].mask else None) for f in ("T", "G", "M", "C")},
                    "gatesFired": ",".join(r.triggered), "missing": ",".join(r.missing),
                    "distance_m": lab.distance_m[i], "days_apart": lab.days_apart[i],
                    "otherMethodsRight": ",".join(k for k in BINARY_METHODS if k != "P" and preds[k][i] == y[i]),
                    "description_a": lab.description_a[i], "description_b": lab.description_b[i],
                    "causeCategory": "", "notes": ""})
    pd.DataFrame(err, columns=None if err else ["pair_id", "error", "causeCategory"]).to_csv(
        os.path.join(FINAL_DIR, "errorsP.csv"), index=False, encoding=ENC)

    # ---- manifest + summary ----
    manifest = {"ranAt": datetime.now().isoformat(timespec="seconds"), "engineVersion": engine.__version__,
                "frozenConfigSha256": cfgHash, "frozenAt": cfg["frozen"], "testSha256": cfg["split"]["testSha256"],
                "testPairs": int(len(test)), "testDuplicates": int(y.sum()), "bootstrap": args.bootstrap,
                "seed": args.seed, "rerunReason": args.rerun, "mainResults": main_rows, "threeWay": tw,
                "clusters": clusterRows, "blockingRecall": round(br_, 4), "statTests": st,
                "hypotheses": hyp, "errorsP": len(err)}
    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False, default=str)
    writeSummary(manifest, mainDf, twDf, clDf, stDf, hypDf)
    print("\nHypotheses:")
    for h in hyp:
        print(f"  {h['hypothesis']}: {h['result']}")
    print(f"\nP errors for the error analysis: {len(err)} (experiments/results/final/errorsP.csv, fill causeCategory)")
    print(f"All outputs: experiments/results/final/   Done in {time.time() - t00:.0f} s.")
    print("The test set has now been used. Do not change parameters and run again.")


def table(df, cols=None):
    df = df if cols is None else df[cols]
    head = "| " + " | ".join(df.columns) + " |\n|" + "---|" * len(df.columns) + "\n"
    return head + "".join("| " + " | ".join("" if pd.isna(v) else str(v) for v in r) + " |\n"
                          for r in df.itertuples(index=False))


def writeSummary(man, mainDf, twDf, clDf, stDf, hypDf):
    txt = (f"# Final test run (weeks 17-18)\n\nRan {man['ranAt']}, engine {man['engineVersion']}, "
           f"{man['testPairs']} test pairs ({man['testDuplicates']} duplicates). Parameters: config/frozenParams.json "
           f"(frozen {man['frozenAt']}, sha256 `{man['frozenConfigSha256'][:16]}`). Test sha256 "
           f"`{man['testSha256'][:16]}`. Nothing was tuned on test.\n\n"
           "## Binary mode (Table: methods compared)\n\n"
           + table(mainDf, ["method", "description", "precision", "recall", "f1", "accuracy", "tp", "fp", "fn", "tn",
                            "msPerPair", "valF1"])
           + "\n## Three-way mode (frozen thresholds)\n\n"
           + table(twDf, ["method", "eMin", "thetaLow", "thetaHigh", "deferralRate", "nDeferred", "autoPrecision",
                          "autoRecall", "autoF1"])
           + "\n## Incident clusters\n\n"
           + table(clDf, ["method", "bcubedP", "bcubedR", "bcubedF1", "clusters", "trueIncidents",
                          "inspectionsAvoided", "wrongMerges", "meanComparisons", "meanMsPerReport"])
           + f"\nBlocking recall: {man['blockingRecall']}\n\n"
           f"## P vs each method (F1 difference, 95% bootstrap CI, {man['bootstrap']} resamples; McNemar exact)\n\n"
           + table(stDf, ["comparison", "f1P", "f1Other", "f1Diff", "ciLow", "ciHigh", "incidentCiLow",
                          "incidentCiHigh", "mcnemarPRightOtherWrong", "mcnemarPWrongOtherRight", "mcnemarP"])
           + "\n## Hypotheses\n\n" + table(hypDf, ["hypothesis", "test", "result", "evidence"]))
    with open(os.path.join(FINAL_DIR, "summary.md"), "w", encoding="utf-8") as f:
        f.write(txt)


if __name__ == "__main__":
    main()

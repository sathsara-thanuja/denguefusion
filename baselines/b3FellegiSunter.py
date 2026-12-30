"""
DengueFusion - Baseline B3: Fellegi-Sunter probabilistic record linkage.

Each pair becomes a comparison vector with one agreement LEVEL per field:
  text      TF-IDF char n-gram cosine (same model as B2)   bands: <0.10 | 0.10-0.30 | 0.30-0.60 | >=0.60
  distance  metres                                         bands: >300 | 150-300 | 50-150 | <=50
  time      days apart                                     bands: >7 | 2-7 | <=2
  category  same site category? (only if the column exists; the dummy data has none -> missing)

m(level) = P(level | same site),  u(level) = P(level | different site).
They are estimated WITHOUT labels by EM (expectation-maximisation) on the TRAIN split, assuming
the fields are independent given match status. Missing values are handled as in Enamorado et al.
(2019, fastLink): a missing field is simply left out of the likelihood (missing at random), both
in EM and in scoring.

Match weight of a pair = sum over non-missing fields of log2( m(level) / u(level) ).
The decision threshold on the weight is tuned on the VALIDATION split (best F1) and frozen in
experiments/results/b3Params.json together with the m and u tables.

Run from the repo root (C:\\denguefusion):
  python baselines\\b3FellegiSunter.py            # EM on train, tune threshold on val, score val
  python baselines\\b3FellegiSunter.py --final    # ONLY at the very end: score sealed test

Outputs in experiments/results/:
  b3Params.json, b3MuTable.csv (m, u and weight per field level), b3Grid.csv,
  b3ValPredictions.csv, b3ValErrors.csv
Needs: pandas, numpy (and b2TextTfidf.py in the same folder).
"""
import argparse, json, os, sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "experiments"))
sys.path.insert(0, os.path.join(ROOT, "baselines"))
from evaluate import evaluate, report, log, checkNotFrozen, RESULTS_DIR, DEFAULT_SPLITS  # noqa: E402
from b2TextTfidf import TfIdf, trainTexts, scores as textScores, saveErrors  # noqa: E402

ENC = "utf-8-sig"
PARAMS = os.path.join(RESULTS_DIR, "b3Params.json")

# band edges; a higher level always means "agrees more"
TEXT_EDGES = [0.10, 0.30, 0.60]          # cosine
DIST_EDGES = [300, 150, 50]              # metres (smaller is better)
TIME_EDGES = [7, 2]                      # days (smaller is better)
CATEGORY_COLUMNS = ("category_a", "category_b")


def levels(pairs, model):
    """Return {field: int array of levels, -1 = missing} and the number of levels per field."""
    text = textScores(model, pairs)
    out = {
        "text": np.digitize(text, TEXT_EDGES),
        "distance": np.digitize(-pairs.distance_m.to_numpy(), [-e for e in DIST_EDGES]),
        "time": np.digitize(-pairs.days_apart.to_numpy(), [-e for e in TIME_EDGES]),
    }
    nLevels = {"text": len(TEXT_EDGES) + 1, "distance": len(DIST_EDGES) + 1, "time": len(TIME_EDGES) + 1}
    a, b = CATEGORY_COLUMNS
    if a in pairs.columns and b in pairs.columns:
        cat = np.where(pairs[a].isna() | pairs[b].isna(), -1, (pairs[a] == pairs[b]).astype(int))
    else:
        cat = np.full(len(pairs), -1)
    out["category"] = cat
    nLevels["category"] = 2
    for f in ("text", "distance", "time"):  # NaN inputs -> missing
        src = {"text": pd.Series(text), "distance": pairs.distance_m, "time": pairs.days_apart}[f]
        out[f] = np.where(src.isna().to_numpy(), -1, out[f])
    return out, nLevels


def runEm(lv, nLevels, iters=1000, tol=1e-8, smooth=1e-3):
    """fastLink-style EM with missing-at-random fields."""
    n = len(next(iter(lv.values())))
    lam = 0.3
    m, u = {}, {}
    for f, L in nLevels.items():
        ramp = np.arange(1, L + 1, dtype=float)
        m[f] = ramp / ramp.sum()              # matches lean to high agreement
        u[f] = ramp[::-1] / ramp.sum()        # non-matches lean to low agreement
    prev = -np.inf
    for _ in range(iters):
        logM = np.full(n, np.log(lam)); logU = np.full(n, np.log(1 - lam))
        for f, x in lv.items():
            ok = x >= 0
            logM[ok] += np.log(m[f][x[ok]]); logU[ok] += np.log(u[f][x[ok]])
        mx = np.maximum(logM, logU)
        ll = float(np.sum(mx + np.log(np.exp(logM - mx) + np.exp(logU - mx))))
        g = 1 / (1 + np.exp(logU - logM))     # P(match | comparison vector)
        lam = float(np.clip(g.mean(), 1e-4, 1 - 1e-4))
        for f, x in lv.items():
            ok = x >= 0
            L = nLevels[f]
            cm = np.bincount(x[ok], weights=g[ok], minlength=L) + smooth
            cu = np.bincount(x[ok], weights=1 - g[ok], minlength=L) + smooth
            m[f], u[f] = cm / cm.sum(), cu / cu.sum()
        if abs(ll - prev) < tol:
            break
        prev = ll
    # guard against label switching: the "match" class must prefer close distance
    if m["distance"][-1] < u["distance"][-1]:
        m, u, lam = u, m, 1 - lam
    return lam, m, u


def weights(lv, m, u):
    w = np.zeros(len(next(iter(lv.values()))))
    for f, x in lv.items():
        ok = x >= 0
        w[ok] += np.log2(m[f][x[ok]] / u[f][x[ok]])
    return w


def predict(pairs, w, threshold):
    out = pairs[["pair_id"]].copy()
    out["pred_label"] = (w >= threshold).astype(int)
    out["score"] = np.round(w, 4)
    return out


def muTable(m, u, nLevels):
    names = {"text": ["<0.10", "0.10-0.30", "0.30-0.60", ">=0.60"],
             "distance": [">300m", "150-300m", "50-150m", "<=50m"],
             "time": [">7d", "2-7d", "<=2d"], "category": ["different", "same"]}
    rows = []
    for f in nLevels:
        for l in range(nLevels[f]):
            rows.append({"field": f, "level": l, "band": names[f][l], "m": round(m[f][l], 4),
                         "u": round(u[f][l], 4), "weight": round(float(np.log2(m[f][l] / u[f][l])), 3)})
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--splits", default=DEFAULT_SPLITS)
    ap.add_argument("--final", action="store_true", help="score the sealed test set with frozen settings")
    ap.add_argument("--retune", action="store_true", help="break the week-14 freeze (logged)")
    args = ap.parse_args()
    os.makedirs(RESULTS_DIR, exist_ok=True)
    if args.final:
        with open(PARAMS, encoding="utf-8") as f:
            p = json.load(f)
        model = TfIdf().fit(trainTexts(args.splits), p.get("ngramMin", 2), p.get("ngramMax", 4))
        m = {k: np.array(v) for k, v in p["m"].items()}
        u = {k: np.array(v) for k, v in p["u"].items()}
        test = pd.read_csv(os.path.join(args.splits, "testSealed", "test.csv"), encoding=ENC)
        lv, _ = levels(test, model)
        pred = predict(test, weights(lv, m, u), p["threshold"])
        pred.to_csv(os.path.join(RESULTS_DIR, "b3TestPredictions.csv"), index=False, encoding=ENC)
        res = evaluate(pred, split="test", unsealTest=True, method="B3")
        report(res)
        log(res, f"W>={p['threshold']:g} (frozen)")
        return

    checkNotFrozen("B3", args.retune)
    model = TfIdf().fit(trainTexts(args.splits), 2, 4)
    train = pd.read_csv(os.path.join(args.splits, "train.csv"), encoding=ENC)
    lvTrain, nLevels = levels(train, model)
    lam, m, u = runEm(lvTrain, nLevels)
    print(f"EM on train ({len(train)} pairs, no labels used): estimated match share = {lam:.2f}")
    table = muTable(m, u, nLevels)
    table.to_csv(os.path.join(RESULTS_DIR, "b3MuTable.csv"), index=False, encoding=ENC)

    val = pd.read_csv(os.path.join(args.splits, "val.csv"), encoding=ENC)
    lvVal, _ = levels(val, model)
    w = weights(lvVal, m, u)
    rows = []
    for t in np.linspace(w.min(), w.max(), 99):
        res = evaluate(predict(val, w, t), split="val", method="B3-grid")
        rows.append({"threshold": round(float(t), 4), "precision": res["precision"],
                     "recall": res["recall"], "f1": res["f1"]})
    grid = pd.DataFrame(rows)
    threshold = float(grid.sort_values(["f1", "threshold"], ascending=[False, False]).iloc[0].threshold)
    grid.round(4).to_csv(os.path.join(RESULTS_DIR, "b3Grid.csv"), index=False, encoding=ENC)
    with open(PARAMS, "w", encoding="utf-8") as f:
        json.dump({"threshold": threshold, "lambda": lam,
                   "m": {k: v.tolist() for k, v in m.items()}, "u": {k: v.tolist() for k, v in u.items()},
                   "textEdges": TEXT_EDGES, "distEdges": DIST_EDGES, "timeEdges": TIME_EDGES,
                   "emFittedOn": "train (unlabelled)", "thresholdTunedOn": "val"}, f, indent=2)
    print(f"Best match-weight threshold on val: W >= {threshold:g}")
    print("m/u table saved to experiments/results/b3MuTable.csv")

    pred = predict(val, w, threshold)
    pred.to_csv(os.path.join(RESULTS_DIR, "b3ValPredictions.csv"), index=False, encoding=ENC)
    res = evaluate(pred, split="val", method="B3")
    report(res)
    log(res, f"W>={threshold:g} EM on train (tuned on val)")
    saveErrors(val, w, res, os.path.join(RESULTS_DIR, "b3ValErrors.csv"), "matchWeight")
    print("\nWrong predictions saved to experiments/results/b3ValErrors.csv (open in Excel).")


if __name__ == "__main__":
    main()

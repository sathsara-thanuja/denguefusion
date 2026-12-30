"""
DengueFusion - Baseline B4: linear weighted sum of the T, G, M (and C) scores.

  S = wT*T + wG*G + wM*M + wC*C        duplicate (1) if S >= threshold

  T  text score     = TF-IDF char n-gram cosine (same model as B2)
  G  spatial score  = max(0, 1 - distance / R)      R = one fixed radius for every pair
  M  temporal score = max(0, 1 - days / W)          W = one fixed window for every pair
  (this script alone uses R = 500 m, W = 14 days; experiments/tuneAll.py tunes R on
   {10, 25, 50, 100} m and W on {3, 5, 7, 10, 14} days and writes them to b4Params.json,
   which --final reads)
  C  context score  = 1 if same category else 0     (only if category columns exist; the
                                                     dummy data has none, so C is dropped)

This is the "same features, simple design" baseline: no accuracy-aware spatial kernel, no
time decay, no gates, no renormalisation, no deferral. Beating B4 shows that the G-MSTEF
DESIGN helps, not just the extra features (H4).

Weights (step 0.1, summing to 1) and the threshold (0.01 to 0.99) are tuned on the
VALIDATION split (best F1) and frozen in experiments/results/b4Params.json.

Run from the repo root (C:\\denguefusion):
  python baselines\\b4LinearSum.py            # tune on val, score val
  python baselines\\b4LinearSum.py --final    # ONLY at the very end: score sealed test

Outputs in experiments/results/:
  b4Params.json, b4Grid.csv (best threshold for each weight set),
  b4ValPredictions.csv, b4ValErrors.csv
Needs: pandas, numpy (and b2TextTfidf.py in the same folder).
"""
import argparse, itertools, json, os, sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "experiments"))
sys.path.insert(0, os.path.join(ROOT, "baselines"))
from evaluate import evaluate, report, log, checkNotFrozen, RESULTS_DIR, DEFAULT_SPLITS, DEFAULT_KEY  # noqa: E402
from b2TextTfidf import TfIdf, trainTexts, scores as textScores, saveErrors  # noqa: E402

ENC = "utf-8-sig"
PARAMS = os.path.join(RESULTS_DIR, "b4Params.json")
RADIUS_M = 500.0
WINDOW_DAYS = 14.0
CATEGORY_COLUMNS = ("category_a", "category_b")


def features(pairs, model, radius=RADIUS_M, window=WINDOW_DAYS):
    f = {"T": textScores(model, pairs),
         "G": np.clip(1 - pairs.distance_m.to_numpy() / radius, 0, 1),
         "M": np.clip(1 - pairs.days_apart.to_numpy() / window, 0, 1)}
    a, b = CATEGORY_COLUMNS
    if a in pairs.columns and b in pairs.columns:
        f["C"] = (pairs[a] == pairs[b]).astype(float).to_numpy()  # missing -> 0
    return f


def combine(feats, w):
    return sum(w[k] * feats[k] for k in w)


def predict(pairs, s, threshold):
    out = pairs[["pair_id"]].copy()
    out["pred_label"] = (s >= threshold).astype(int)
    out["score"] = np.round(s, 4)
    return out


def f1Fast(y, s, thresholds):
    """F1 for many thresholds at once (grid search only; final numbers come from evaluate.py)."""
    p = s[None, :] >= thresholds[:, None]
    tp = (p & (y == 1)).sum(1); fp = (p & (y == 0)).sum(1); fn = (~p & (y == 1)).sum(1)
    return np.where(tp > 0, 2 * tp / np.maximum(2 * tp + fp + fn, 1), 0.0)


def weightGrid(names, step=0.1):
    k = int(round(1 / step))
    for combo in itertools.product(range(k + 1), repeat=len(names)):
        if sum(combo) == k:
            yield {n: c / k for n, c in zip(names, combo)}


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
        test = pd.read_csv(os.path.join(args.splits, "testSealed", "test.csv"), encoding=ENC)
        s = combine(features(test, model, p.get("radiusM", RADIUS_M), p.get("windowDays", WINDOW_DAYS)),
                    p["weights"])
        pred = predict(test, s, p["threshold"])
        pred.to_csv(os.path.join(RESULTS_DIR, "b4TestPredictions.csv"), index=False, encoding=ENC)
        res = evaluate(pred, split="test", unsealTest=True, method="B4")
        report(res)
        log(res, f"w={p['weights']} S>={p['threshold']:g} (frozen)")
        return

    checkNotFrozen("B4", args.retune)
    model = TfIdf().fit(trainTexts(args.splits), 2, 4)
    val = pd.read_csv(os.path.join(args.splits, "val.csv"), encoding=ENC)
    key = pd.read_csv(DEFAULT_KEY, encoding=ENC)[["pair_id", "true_label"]]
    y = val[["pair_id"]].merge(key, on="pair_id", how="left").true_label.to_numpy()
    feats = features(val, model)
    print(f"Features used: {', '.join(feats)}" + ("" if "C" in feats else "  (no category columns -> C dropped)"))

    thresholds = np.round(np.arange(1, 100) / 100, 2)
    rows = []
    for w in weightGrid(list(feats)):
        f1s = f1Fast(y, combine(feats, w), thresholds)
        i = int(np.argmax(f1s))
        rows.append({**{f"w{k}": v for k, v in w.items()}, "threshold": thresholds[i], "f1": f1s[i]})
    grid = pd.DataFrame(rows).sort_values("f1", ascending=False, kind="mergesort")
    grid.round(4).to_csv(os.path.join(RESULTS_DIR, "b4Grid.csv"), index=False, encoding=ENC)
    best = grid.iloc[0]
    w = {k: float(best[f"w{k}"]) for k in feats}
    threshold = float(best.threshold)
    with open(PARAMS, "w", encoding="utf-8") as f:
        json.dump({"weights": w, "threshold": threshold, "radiusM": RADIUS_M, "windowDays": WINDOW_DAYS,
                   "tunedOn": "val"}, f, indent=2)
    print("Best on val: S = " + " + ".join(f"{v:g}*{k}" for k, v in w.items()) + f"  >= {threshold:g}")

    s = combine(feats, w)
    pred = predict(val, s, threshold)
    pred.to_csv(os.path.join(RESULTS_DIR, "b4ValPredictions.csv"), index=False, encoding=ENC)
    res = evaluate(pred, split="val", method="B4")
    report(res)
    log(res, "w=" + "/".join(f"{k}{v:g}" for k, v in w.items()) + f" S>={threshold:g} (tuned on val)")
    saveErrors(val, s, res, os.path.join(RESULTS_DIR, "b4ValErrors.csv"), "score")
    print("\nWrong predictions saved to experiments/results/b4ValErrors.csv (open in Excel).")


if __name__ == "__main__":
    main()

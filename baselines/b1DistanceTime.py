"""
DengueFusion - Baseline B1: distance + time thresholds only (no text).

Rule:  duplicate (1)  if  distance_m <= D  AND  days_apart <= T,  else 0.

D and T are chosen by grid search on the VALIDATION split (best F1). The training
split is not needed because the rule has nothing to learn except these two numbers.
The chosen values are saved to experiments/results/b1Params.json and are then
FROZEN: the final test run reads them from that file and does not search again.

Run from the repo root (C:\\denguefusion):
  python baselines\\b1DistanceTime.py            # tune on val, score val
  python baselines\\b1DistanceTime.py --final    # ONLY at the very end: score sealed test

Outputs in experiments/results/:
  b1Grid.csv              - F1 for every (D, T) tried on val
  b1Params.json           - chosen D, T
  b1ValPredictions.csv   - pair_id, pred_label, score  (also scored by evaluate.py)
  b1ValErrors.csv        - wrong predictions with both descriptions (open in Excel)
"""
import argparse, json, os, sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "experiments"))
from evaluate import evaluate, report, log, checkNotFrozen, RESULTS_DIR, DEFAULT_SPLITS  # noqa: E402

ENC = "utf-8-sig"
PARAMS = os.path.join(RESULTS_DIR, "b1Params.json")


def predict(pairs, d, t):
    out = pairs[["pair_id"]].copy()
    out["pred_label"] = ((pairs.distance_m <= d) & (pairs.days_apart <= t)).astype(int)
    # simple closeness score in [0, 1] (for later PR curves); not used by the rule
    out["score"] = (1 - pairs.distance_m.clip(upper=500) / 500) * (1 - pairs.days_apart.clip(upper=14) / 14)
    return out


def tune(val):
    rows = []
    for d in range(10, 501, 10):
        for t10 in range(5, 141, 5):
            t = t10 / 10
            m = evaluate(predict(val, d, t), split="val", method="B1-grid")
            rows.append({"distance_m": d, "days": t, "precision": m["precision"],
                         "recall": m["recall"], "f1": m["f1"]})
    grid = pd.DataFrame(rows)
    # best F1; ties -> the tighter (smaller) thresholds
    best = grid.sort_values(["f1", "distance_m", "days"], ascending=[False, True, True]).iloc[0]
    return grid, float(best.distance_m), float(best.days)


def saveErrors(pairs, m, path):
    rows = m["rows"]
    wrong = rows[rows.true_label != rows.pred_label][["pair_id", "true_label", "pred_label", "pair_type"]]
    cols = ["pair_id", "distance_m", "days_apart", "language_a", "language_b",
            "description_a", "description_b"]
    wrong = wrong.merge(pairs[cols], on="pair_id")
    wrong["error"] = wrong.pred_label.map({1: "false positive", 0: "false negative"})
    wrong.to_csv(path, index=False, encoding=ENC)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--splits", default=DEFAULT_SPLITS)
    ap.add_argument("--final", action="store_true", help="score the sealed test set with frozen D, T")
    ap.add_argument("--retune", action="store_true", help="break the week-14 freeze (logged)")
    args = ap.parse_args()
    os.makedirs(RESULTS_DIR, exist_ok=True)

    if args.final:
        with open(PARAMS, encoding="utf-8") as f:
            p = json.load(f)
        test = pd.read_csv(os.path.join(args.splits, "testSealed", "test.csv"), encoding=ENC)
        pred = predict(test, p["distance_m"], p["days"])
        pred.to_csv(os.path.join(RESULTS_DIR, "b1TestPredictions.csv"), index=False, encoding=ENC)
        m = evaluate(pred, split="test", unsealTest=True, method="B1")
        report(m)
        log(m, f"D={p['distance_m']:g}m T={p['days']:g}d (frozen)")
        return

    checkNotFrozen("B1", args.retune)
    val = pd.read_csv(os.path.join(args.splits, "val.csv"), encoding=ENC)
    grid, d, t = tune(val)
    grid.round(4).to_csv(os.path.join(RESULTS_DIR, "b1Grid.csv"), index=False, encoding=ENC)
    with open(PARAMS, "w", encoding="utf-8") as f:
        json.dump({"distance_m": d, "days": t, "tunedOn": "val"}, f, indent=2)
    print(f"Best thresholds on val: distance <= {d:g} m and days <= {t:g}")

    pred = predict(val, d, t)
    pred.to_csv(os.path.join(RESULTS_DIR, "b1ValPredictions.csv"), index=False, encoding=ENC)
    m = evaluate(pred, split="val", method="B1")
    report(m)
    log(m, f"D={d:g}m T={t:g}d (tuned on val)")
    saveErrors(val, m, os.path.join(RESULTS_DIR, "b1ValErrors.csv"))
    print("\nWrong predictions saved to experiments/results/b1ValErrors.csv (open in Excel).")


if __name__ == "__main__":
    main()

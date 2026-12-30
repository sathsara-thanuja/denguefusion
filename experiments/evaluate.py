"""
DengueFusion - shared evaluation script. EVERY method (B1-B4, G-MSTEF) is scored here,
so all numbers in the report are computed the same way.

Input: a predictions CSV with columns  pair_id, pred_label  (1 = same site / duplicate,
0 = different). An optional  score  column is kept but not needed.

It compares against answer_key.csv (true_label) for the pairs of ONE split and prints
precision, recall, F1 (positive class = 1) plus a breakdown by pair type.
Each run is appended to experiments/results/resultsLog.csv.

Run from the repo root (C:\\denguefusion):
  python experiments\\evaluate.py --pred experiments\\results\\b1ValPredictions.csv --split val --method B1
The test split is sealed. It only runs with --unsealTest, and every unseal is logged.

It can also be imported:
  from evaluate import evaluate
  metrics = evaluate(predDf, split="val")
"""
import argparse, hashlib, json, os
from datetime import datetime

import pandas as pd

ENC = "utf-8-sig"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_KEY = os.path.join(ROOT, "data", "dummy", "answer_key.csv")
DEFAULT_SPLITS = os.path.join(ROOT, "data", "dummy", "splits")
RESULTS_DIR = os.path.join(ROOT, "experiments", "results")
FROZEN_CONFIG = os.path.join(ROOT, "config", "frozenParams.json")


def checkNotFrozen(method, retune=False):
    """Stop a baseline from re-tuning (and overwriting its params) after the week-14 freeze."""
    if not os.path.exists(FROZEN_CONFIG):
        return
    if not retune:
        raise SystemExit(f"{method}: parameters are frozen in config/frozenParams.json (weeks 13-14). "
                         "Use --final for the test run, or --retune to break the freeze on purpose.")
    os.makedirs(RESULTS_DIR, exist_ok=True)
    with open(os.path.join(RESULTS_DIR, "freezeBreakLog.txt"), "a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')}  {method} re-tuned after the freeze\n")


def checkSeal(splitsDir):
    """Make sure the sealed test file was not changed after splitting."""
    with open(os.path.join(splitsDir, "splitManifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    with open(os.path.join(splitsDir, "testSealed", "test.csv"), "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    if digest != manifest["testSha256"]:
        raise SystemExit("testSealed/test.csv was changed after the split was made. Stop.")


def evaluate(pred, split="val", keyPath=DEFAULT_KEY, splitsDir=DEFAULT_SPLITS,
             unsealTest=False, method="unnamed"):
    if split == "test":
        if not unsealTest:
            raise SystemExit("The test split is sealed. Pass --unsealTest (unsealTest=True) "
                             "only for the FINAL run, after all tuning is finished.")
        checkSeal(splitsDir)
        os.makedirs(RESULTS_DIR, exist_ok=True)
        with open(os.path.join(RESULTS_DIR, "testUnsealLog.txt"), "a", encoding="utf-8") as f:
            f.write(f"{datetime.now().isoformat(timespec='seconds')}  test unsealed for: {method}\n")

    key = pd.read_csv(keyPath, encoding=ENC)
    assign = pd.read_csv(os.path.join(splitsDir, "splitAssignment.csv"), encoding=ENC)
    if split != "all":
        ids = set(assign.loc[assign.split == split, "pair_id"])
        key = key[key.pair_id.isin(ids)]

    pred = pred[["pair_id", "pred_label"]].copy()
    if pred.pair_id.duplicated().any():
        raise SystemExit("predictions have duplicate pair_id rows")
    missing = set(key.pair_id) - set(pred.pair_id)
    if missing:
        raise SystemExit(f"{len(missing)} pairs of the '{split}' split have no prediction, "
                         f"e.g. {sorted(missing)[:5]}")
    df = key.merge(pred, on="pair_id", how="left")  # extra predictions are ignored
    y, p = df.true_label.astype(int), df.pred_label.astype(int)

    tp = int(((y == 1) & (p == 1)).sum()); fp = int(((y == 0) & (p == 1)).sum())
    fn = int(((y == 1) & (p == 0)).sum()); tn = int(((y == 0) & (p == 0)).sum())
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    acc = (tp + tn) / len(df) if len(df) else 0.0

    # breakdown: duplicates -> share found (recall); non-duplicates -> share wrongly merged
    byType = {}
    if "pair_type" in df.columns:
        for t, g in df.groupby("pair_type"):
            rate = float((g.pred_label == 1).mean())
            byType[t] = {"n": int(len(g)), "predictedDupRate": round(rate, 3)}

    return {"method": method, "split": split, "n": int(len(df)), "tp": tp, "fp": fp,
            "fn": fn, "tn": tn, "precision": prec, "recall": rec, "f1": f1,
            "accuracy": acc, "byType": byType, "rows": df}


def report(m):
    print(f"\n=== {m['method']} on {m['split']} ({m['n']} pairs) ===")
    print(f"  Precision {m['precision']:.3f}   Recall {m['recall']:.3f}   "
          f"F1 {m['f1']:.3f}   Accuracy {m['accuracy']:.3f}")
    print(f"  TP {m['tp']}  FP {m['fp']}  FN {m['fn']}  TN {m['tn']}")
    if m["byType"]:
        print("  By pair type (dup_* should be near 1.0, neg_* near 0.0):")
        for t, v in m["byType"].items():
            print(f"    {t:15s} n={v['n']:4d}  predicted duplicate: {v['predictedDupRate']:.1%}")


def log(m, note=""):
    os.makedirs(RESULTS_DIR, exist_ok=True)
    path = os.path.join(RESULTS_DIR, "resultsLog.csv")
    row = {"time": datetime.now().isoformat(timespec="seconds"), "method": m["method"],
           "split": m["split"], "n": m["n"], "precision": round(m["precision"], 4),
           "recall": round(m["recall"], 4), "f1": round(m["f1"], 4),
           "accuracy": round(m["accuracy"], 4), "tp": m["tp"], "fp": m["fp"],
           "fn": m["fn"], "tn": m["tn"], "note": note}
    pd.DataFrame([row]).to_csv(path, mode="a", index=False, encoding=ENC,
                               header=not os.path.exists(path))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", required=True, help="CSV with pair_id, pred_label")
    ap.add_argument("--split", default="val", choices=["train", "val", "test", "all"])
    ap.add_argument("--method", default=None, help="name for the log, e.g. B1")
    ap.add_argument("--key", default=DEFAULT_KEY)
    ap.add_argument("--splits", default=DEFAULT_SPLITS)
    ap.add_argument("--unsealTest", action="store_true")
    ap.add_argument("--note", default="")
    args = ap.parse_args()

    pred = pd.read_csv(args.pred, encoding=ENC)
    method = args.method or os.path.splitext(os.path.basename(args.pred))[0]
    m = evaluate(pred, args.split, args.key, args.splits, args.unsealTest, method)
    report(m)
    log(m, args.note)


if __name__ == "__main__":
    main()

"""
DengueFusion - Baseline B2: text similarity only (TF-IDF on character n-grams).

Rule:  duplicate (1)  if  cosine(TF-IDF(description_a), TF-IDF(description_b)) >= S,  else 0.

Why character n-grams? They work the same for Sinhala, Tamil and English (no tokenizer
or stemmer needed) and they tolerate typos and small spelling changes.
Text cleaning: Unicode NFC, lower-case, remove zero-width joiners (Sinhala ZWJ), and
replace punctuation/digits with spaces.

- The IDF weights are learned from the TRAIN split's report texts only.
- The threshold S is chosen on the VALIDATION split (best F1), then frozen in
  experiments/results/b2Params.json for the final test run.
- No distance or time is used: this baseline shows how far text alone goes
  (expect it to miss cross-language duplicates; that is the point of comparing).
Only pandas + numpy (no scikit-learn needed).

Run from the repo root (C:\\denguefusion):
  python baselines\\b2TextTfidf.py              # tune on val, score val
  python baselines\\b2TextTfidf.py --final      # ONLY at the very end: score sealed test
Options: --ngramMin 2 --ngramMax 4

Outputs in experiments/results/:
  b2Grid.csv, b2Params.json, b2ValPredictions.csv, b2ValErrors.csv
"""
import argparse, json, math, os, re, sys, unicodedata
from collections import Counter

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "experiments"))
from evaluate import evaluate, report, log, checkNotFrozen, RESULTS_DIR, DEFAULT_SPLITS  # noqa: E402

ENC = "utf-8-sig"
PARAMS = os.path.join(RESULTS_DIR, "b2Params.json")
ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\ufeff"), None)


def clean(text):
    t = unicodedata.normalize("NFC", str(text)).translate(ZERO_WIDTH).lower()
    # \W would also split Sinhala/Tamil vowel signs (they are Unicode "marks"), so keep marks
    t = "".join(ch if (ch.isalpha() or unicodedata.category(ch).startswith("M")) else " " for ch in t)
    return " ".join(t.split())


def ngrams(text, lo, hi):
    """Character n-grams inside word boundaries (like sklearn's char_wb)."""
    out = Counter()
    for w in clean(text).split():
        w = f" {w} "
        for n in range(lo, hi + 1):
            for i in range(len(w) - n + 1):
                out[w[i:i + n]] += 1
    return out


class TfIdf:
    def fit(self, texts, lo, hi):
        self.lo, self.hi = lo, hi
        df = Counter()
        for t in texts:
            df.update(set(ngrams(t, lo, hi)))
        n = len(texts)
        self.idf = {g: math.log((1 + n) / (1 + c)) + 1 for g, c in df.items()}  # smooth idf
        self.unseen = math.log(1 + n) + 1  # n-gram never seen in train
        return self

    def vec(self, text):
        v = {g: (1 + math.log(c)) * self.idf.get(g, self.unseen)  # sublinear tf
             for g, c in ngrams(text, self.lo, self.hi).items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {g: x / norm for g, x in v.items()}

    def cosine(self, a, b):
        va, vb = self.vec(a), self.vec(b)
        if len(va) > len(vb):
            va, vb = vb, va
        return sum(x * vb.get(g, 0.0) for g, x in va.items())


def trainTexts(splitsDir):
    tr = pd.read_csv(os.path.join(splitsDir, "train.csv"), encoding=ENC)
    texts = pd.concat([tr[["report_id_a", "description_a"]].set_axis(["rid", "d"], axis=1),
                       tr[["report_id_b", "description_b"]].set_axis(["rid", "d"], axis=1)])
    return texts.drop_duplicates("rid")["d"].tolist()  # each train report counted once


def scores(model, pairs):
    return np.array([model.cosine(a, b) for a, b in zip(pairs.description_a, pairs.description_b)])


def predict(pairs, sims, s):
    out = pairs[["pair_id"]].copy()
    out["pred_label"] = (sims >= s).astype(int)
    out["score"] = np.round(sims, 4)
    return out


def saveErrors(pairs, sims, m, path, scoreName="similarity"):
    rows = m["rows"]
    wrong = rows[rows.true_label != rows.pred_label][["pair_id", "true_label", "pred_label", "pair_type"]]
    extra = pairs[["pair_id", "distance_m", "days_apart", "language_a", "language_b",
                   "description_a", "description_b"]].assign(**{scoreName: np.round(sims, 3)})
    wrong = wrong.merge(extra, on="pair_id")
    wrong["error"] = wrong.pred_label.map({1: "false positive", 0: "false negative"})
    wrong.to_csv(path, index=False, encoding=ENC)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--splits", default=DEFAULT_SPLITS)
    ap.add_argument("--ngramMin", type=int, default=2)
    ap.add_argument("--ngramMax", type=int, default=4)
    ap.add_argument("--final", action="store_true", help="score the sealed test set with frozen settings")
    ap.add_argument("--retune", action="store_true", help="break the week-14 freeze (logged)")
    args = ap.parse_args()
    os.makedirs(RESULTS_DIR, exist_ok=True)

    if args.final:
        with open(PARAMS, encoding="utf-8") as f:
            p = json.load(f)
        model = TfIdf().fit(trainTexts(args.splits), p["ngramMin"], p["ngramMax"])
        test = pd.read_csv(os.path.join(args.splits, "testSealed", "test.csv"), encoding=ENC)
        pred = predict(test, scores(model, test), p["threshold"])
        pred.to_csv(os.path.join(RESULTS_DIR, "b2TestPredictions.csv"), index=False, encoding=ENC)
        m = evaluate(pred, split="test", unsealTest=True, method="B2")
        report(m)
        log(m, f"S={p['threshold']:g} char{p['ngramMin']}-{p['ngramMax']} (frozen)")
        return

    checkNotFrozen("B2", args.retune)
    model = TfIdf().fit(trainTexts(args.splits), args.ngramMin, args.ngramMax)
    val = pd.read_csv(os.path.join(args.splits, "val.csv"), encoding=ENC)
    sims = scores(model, val)

    rows = []
    for s100 in range(1, 100):
        s = s100 / 100
        m = evaluate(predict(val, sims, s), split="val", method="B2-grid")
        rows.append({"threshold": s, "precision": m["precision"], "recall": m["recall"], "f1": m["f1"]})
    grid = pd.DataFrame(rows)
    # best F1; ties -> the stricter (higher) threshold
    s = float(grid.sort_values(["f1", "threshold"], ascending=[False, False]).iloc[0].threshold)
    grid.round(4).to_csv(os.path.join(RESULTS_DIR, "b2Grid.csv"), index=False, encoding=ENC)
    with open(PARAMS, "w", encoding="utf-8") as f:
        json.dump({"threshold": s, "ngramMin": args.ngramMin, "ngramMax": args.ngramMax,
                   "idfFittedOn": "train", "thresholdTunedOn": "val"}, f, indent=2)
    print(f"Best similarity threshold on val: cosine >= {s:g}  (char {args.ngramMin}-{args.ngramMax}-grams)")

    pred = predict(val, sims, s)
    pred.to_csv(os.path.join(RESULTS_DIR, "b2ValPredictions.csv"), index=False, encoding=ENC)
    m = evaluate(pred, split="val", method="B2")
    report(m)
    log(m, f"S={s:g} char{args.ngramMin}-{args.ngramMax} (tuned on val)")
    saveErrors(val, sims, m, os.path.join(RESULTS_DIR, "b2ValErrors.csv"))
    print("\nWrong predictions saved to experiments/results/b2ValErrors.csv (open in Excel).")


if __name__ == "__main__":
    main()

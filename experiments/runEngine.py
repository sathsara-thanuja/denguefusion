"""
DengueFusion - run the G-MSTEF engine on the validation split, module by module.

Modules built so far: (a) CCN -> T, (b) spatial kernel -> G, (c) temporal decay -> M,
(d) context -> C,
(e) gated, coverage-aware fusion -> S, E (uses whatever of T, G, M, C was run),
(f) three-way decision: Duplicate / Possible Duplicate (deferred to PHI) / Non-Duplicate. Fusion (e) is not built yet, so
each module is checked ALONE:
  - CCN (concept IDF + char 3-5-gram IDF) is fitted on the TRAIN split's reports only
  - T, m_T, G, m_G are computed for every VAL pair and saved to one CSV
  - DIAGNOSTIC ONLY: for the module named by --diagnose (default: the last one), the threshold
    with the best val F1 is picked and scored with evaluate.py, to see what the module alone does.
    This is not the tuned G-MSTEF (tuning = weeks 13-14).
  - writes a lexicon coverage report on TRAIN reports (which words are not in the BSCL yet)

Run from the repo root (C:\\denguefusion):
  python experiments\\runEngine.py                   # modules a-f ; diagnose f (three-way)
  python experiments\\runEngine.py --diagnose a      # T only again
Options: --modules a,b,c,d,e,f  --lexicon lexicon\\bsclV1.csv  --ngramMin 3 --ngramMax 5  --noNgram
         --defaultAccuracy 30  --fixedSigma (ablation A2: no accuracy-adaptive kernel)
         --lambdaDays 7  --noStatus (ablation: ignore report status)
         --weights 0.35,0.30,0.20,0.15  --kappa 3  --rho 0.5  --gates space,status,conflict (or none)
         --noRenormalise  --eMin 0.5  --beta 0.2  --thetaLow/--thetaHigh (fixed, else chosen on val)

Outputs:
  experiments/results/gmstefValEvidence.csv          pair_id, T, mT, ..., G, mG, distance, sigma ...
  experiments/results/gmstef<X>ValPredictions.csv    pair_id, pred_label, score  (X = A to F)
  experiments/results/gmstefFValDecisions.csv       (f) decision + reason for every val pair
  experiments/results/threeWayLog.csv                (f) auto P/R/F1 and deferral rate per run
  experiments/results/gmstef<X>ValErrors.csv         wrong predictions with descriptions (Excel)
  experiments/results/gmstef<X>Info.json             settings of the diagnostic run
  lexicon/coverageTrain.csv                          unmapped content words with counts
"""
import argparse, json, os, sys
from collections import Counter

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "experiments"))
from evaluate import evaluate, report, log, RESULTS_DIR, DEFAULT_SPLITS  # noqa: E402
from engine.ccn import Ccn  # noqa: E402
from engine.lexicon import Lexicon  # noqa: E402
from engine.preprocess import makeReport  # noqa: E402
from engine.spatial import Spatial  # noqa: E402
from engine.temporal import Temporal  # noqa: E402
from engine.context import Context  # noqa: E402
from engine.fusion import Fusion, FEATURES  # noqa: E402
from engine.decision import chooseThresholds, decide, threeWayMetrics  # noqa: E402

ENC = "utf-8-sig"
DEFAULT_LEXICON = os.path.join(ROOT, "lexicon", "bsclV1.csv")


STRUCTURED_COLS = {"category": "category", "siteType": "site_type", "area": "area"}


def reportsOf(pairs):
    """Unique Report objects of a pairs file, keyed by report id.
    Optional columns (the dummy data has none of them): accuracy_m_a/_b (GPS accuracy, m),
    status_a/_b and closed_at_a/_b (report status and when it was closed),
    category_a/_b, site_type_a/_b, area_a/_b (structured fields for module (d))."""
    def opt(row, name):
        v = row.get(name)
        return None if v is None or (isinstance(v, float) and np.isnan(v)) or v == "" else v

    out = {}
    for s in ("a", "b"):
        for row in pairs.to_dict("records"):
            rid = row[f"report_id_{s}"]
            if rid in out:
                continue
            closed = opt(row, f"closed_at_{s}")
            out[rid] = makeReport(rid, row[f"description_{s}"], lang=row[f"language_{s}"],
                                  lat=row[f"lat_{s}"], lon=row[f"lon_{s}"],
                                  accuracyM=opt(row, f"accuracy_m_{s}"),
                                  reportedAt=pd.to_datetime(row[f"reported_at_{s}"])
                                  if isinstance(row[f"reported_at_{s}"], str) else None,
                                  status=opt(row, f"status_{s}"),
                                  closedAt=pd.to_datetime(closed) if closed else None,
                                  structured={k: opt(row, f"{col}_{s}") for k, col in STRUCTURED_COLS.items()})
    return out


def allEvidence(pairs, reps, ccn, spatial, temporal, context, fusion, modules):
    rows = []
    for p in pairs.itertuples(index=False):
        a, b = reps[p.report_id_a], reps[p.report_id_b]
        row = {"pair_id": p.pair_id}
        evs = {}
        ccn.prepare(a)
        ccn.prepare(b)  # concepts are needed by (b) for the site class too
        if "a" in modules:
            ev = evs["T"] = ccn.evidence(a, b)
            d = ev.details
            row.update({"T": round(ev.score, 4), "mT": ev.mask,
                        "tConcept": round(d["tConcept"], 4), "tNgram": round(d["tNgram"], 4),
                        "sameLanguage": int(d["sameLanguage"]), "shared": " ".join(d["shared"]),
                        "onlyA": " ".join(d["onlyA"]), "onlyB": " ".join(d["onlyB"]),
                        "reasonT": d["reason"]})
        if "b" in modules:
            ev = evs["G"] = spatial.evidence(a, b)
            d = ev.details
            r = (lambda v: None if v is None else round(v, 2))
            row.update({"G": round(ev.score, 4), "mG": ev.mask, "distanceM": r(d["distanceM"]),
                        "sigmaM": r(d["sigmaM"]), "dOverSigma": r(d["dOverSigma"]),
                        "siteClass": d["siteClass"], "accuracyDefaulted": int(d["accuracyDefaulted"]),
                        "reasonG": d["reason"]})
        if "c" in modules:
            ev = evs["M"] = temporal.evidence(a, b)
            d = ev.details
            row.update({"M": round(ev.score, 4), "mM": ev.mask,
                        "deltaDays": None if d["deltaDays"] is None else round(d["deltaDays"], 3),
                        "statusReset": int(d["statusReset"]), "reasonM": d["reason"]})
        if "d" in modules:
            ev = evs["C"] = context.evidence(a, b)
            d = ev.details
            row.update({"C": round(ev.score, 4), "mC": ev.mask, "fieldsCompared": " ".join(d["compared"]),
                        "fieldsDiffer": " ".join(d["differ"]), "reasonC": d["reason"]})
        if "e" in modules:
            fr = fusion.fuse(evs)
            row.update({"S": round(fr.score, 4), "E": round(fr.coverage, 4), "mE": int(fr.coverage > 0),
                        "sBeforeGates": round(fr.base, 4), "gatesTriggered": " ".join(fr.triggered),
                        "missingFeatures": " ".join(fr.missing)})
        rows.append(row)
    return pd.DataFrame(rows)


SCORE_OF = {"a": ("T", "mT", "T only"), "b": ("G", "mG", "G only"), "c": ("M", "mM", "M only"),
            "d": ("C", "mC", "C only"), "e": ("S", "mE", "fused S")}


def coverageReport(reps, lexicon, path):
    mapped = total = 0
    unmapped = Counter()
    for r in reps.values():
        m, c, un = lexicon.coverage(r.text)
        mapped, total = mapped + m, total + c
        unmapped.update((t, r.lang) for t in un)
    rows = [{"token": t, "lang": l, "count": n} for (t, l), n in unmapped.most_common()]
    pd.DataFrame(rows, columns=["token", "lang", "count"]).to_csv(path, index=False, encoding=ENC)
    return mapped / total if total else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--splits", default=DEFAULT_SPLITS)
    ap.add_argument("--lexicon", default=DEFAULT_LEXICON)
    ap.add_argument("--ngramMin", type=int, default=3)
    ap.add_argument("--ngramMax", type=int, default=5)
    ap.add_argument("--noNgram", action="store_true", help="ablation: T = T_concept only")
    ap.add_argument("--modules", default="a,b,c,d,e,f", help="modules to run, e.g. a,b,c,d,e,f")
    ap.add_argument("--diagnose", default=None, help="module to score alone (default: last of --modules)")
    ap.add_argument("--defaultAccuracy", type=float, default=30.0, help="a_0 in metres")
    ap.add_argument("--fixedSigma", action="store_true", help="ablation A2: fixed sigma, no accuracy/site scale")
    ap.add_argument("--lambdaDays", type=float, default=7.0, help="temporal decay constant lambda (days)")
    ap.add_argument("--noStatus", action="store_true", help="ablation: ignore report status (no reset)")
    ap.add_argument("--weights", default="0.35,0.30,0.20,0.15", help="w_T,w_G,w_M,w_C (sum 1)")
    ap.add_argument("--kappa", type=float, default=3.0, help="spatial veto multiplier")
    ap.add_argument("--rho", type=float, default=0.5, help="concept conflict penalty")
    ap.add_argument("--gates", default="space,status,conflict", help="gates to use, or 'none'")
    ap.add_argument("--noRenormalise", action="store_true", help="ablation: plain weighted sum, no renormalising")
    ap.add_argument("--eMin", type=float, default=0.5, help="minimum evidence coverage E_min")
    ap.add_argument("--beta", type=float, default=0.2, help="review budget: max deferral rate")
    ap.add_argument("--thetaLow", type=float, default=None, help="fixed theta_low (else chosen on val)")
    ap.add_argument("--thetaHigh", type=float, default=None, help="fixed theta_high (else chosen on val)")
    args = ap.parse_args()
    modules = [m.strip() for m in args.modules.split(",") if m.strip()]
    if not set(modules) <= set(SCORE_OF) | {"f"}:
        raise SystemExit(f"only modules {sorted(SCORE_OF) + ['f']} exist so far")
    if "f" in modules and "e" not in modules:
        raise SystemExit("module f needs module e (it decides on S and E)")
    diag = args.diagnose or modules[-1]
    if diag not in modules:
        raise SystemExit("--diagnose must be one of --modules")
    os.makedirs(RESULTS_DIR, exist_ok=True)

    lexicon = Lexicon.load(args.lexicon)
    train = pd.read_csv(os.path.join(args.splits, "train.csv"), encoding=ENC)
    val = pd.read_csv(os.path.join(args.splits, "val.csv"), encoding=ENC)
    trainReps, valReps = reportsOf(train), reportsOf(val)

    ccn = Ccn(lexicon, args.ngramMin, args.ngramMax, useNgram=not args.noNgram).fit(trainReps.values())
    spatial = Spatial(defaultAccuracy=args.defaultAccuracy, adaptive=not args.fixedSigma)
    temporal = Temporal(lam=args.lambdaDays, statusAware=not args.noStatus)
    context = Context()
    weights = dict(zip(FEATURES, (float(x) for x in args.weights.split(","))))
    gates = () if args.gates.strip().lower() == "none" else tuple(g.strip() for g in args.gates.split(",") if g.strip())
    fusion = Fusion(weights=weights, kappa=args.kappa, rho=args.rho, gates=gates,
                    renormalise=not args.noRenormalise)
    cov = coverageReport(trainReps, lexicon, os.path.join(ROOT, "lexicon", "coverageTrain.csv"))
    withConcepts = np.mean([bool(r.concepts) for r in trainReps.values()])
    print(f"Lexicon {lexicon.version}: {len(set(lexicon.groupOf))} concepts. Train reports: {len(trainReps)}")
    print(f"  content-word coverage on train: {cov:.1%}   reports with >= 1 concept: {withConcepts:.1%}")
    print("  unmapped words -> lexicon/coverageTrain.csv")

    ev = allEvidence(val, valReps, ccn, spatial, temporal, context, fusion, modules)
    key = pd.read_csv(os.path.join(ROOT, "data", "dummy", "answer_key.csv"), encoding=ENC)
    ev.merge(val[["pair_id", "language_a", "language_b", "description_a", "description_b"]], on="pair_id") \
      .to_csv(os.path.join(RESULTS_DIR, "gmstefValEvidence.csv"), index=False, encoding=ENC)
    typed = ev.merge(key[["pair_id", "pair_type"]], on="pair_id")
    for mod in [m for m in modules if m in SCORE_OF]:
        col, maskCol, _ = SCORE_OF[mod]
        print(f"  ({mod}) val pairs with {maskCol} = 0: {int((ev[maskCol] == 0).sum())} of {len(ev)}")
        if (ev[maskCol] == 0).all():
            print(f"  ({mod}) {col} is missing for every pair, so there is nothing to average")
            continue
        means = typed.groupby("pair_type")[col].mean()
        print(f"  ({mod}) mean {col} on val by pair type: " + ", ".join(f"{k} {v:.2f}" for k, v in means.items()))
    if "b" in modules:
        print(f"  (b) pairs using default accuracy a_0 = {args.defaultAccuracy:g} m: "
              f"{int(ev.accuracyDefaulted.sum())} of {len(ev)}; site classes: "
              + ", ".join(f"{k} {v}" for k, v in ev.siteClass.value_counts().items()))
    if "e" in modules:
        trig = ev.gatesTriggered.fillna("").str.split().explode().value_counts()
        print(f"  (e) weights {weights}, kappa {args.kappa:g}, rho {args.rho:g}, gates {list(gates) or 'none'}"
              f"{', no renormalising' if args.noRenormalise else ''}")
        print(f"  (e) mean coverage E: {ev.E.mean():.2f}; gates fired: "
              + (", ".join(f"{k} {v}" for k, v in trig.items()) or "none"))
    if "c" in modules:
        print(f"  (c) lambda = {args.lambdaDays:g} days; status resets: {int(ev.statusReset.sum())} of {len(ev)}"
              + (" (no status column in this data)" if "status_a" not in val.columns else ""))

    if diag == "f":
        threeWay(ev, key, args, modules)
        return

    # diagnostic threshold sweep on val for ONE module (NOT the final tuning)
    col, maskCol, label = SCORE_OF[diag]
    if (ev[maskCol] == 0).all():
        print(f"\n({diag}) {maskCol} = 0 for all {len(ev)} val pairs: this data has no "
              + ("category / site_type / area columns" if diag == "d" else "values for this module")
              + f". No diagnostic score is logged. Evidence saved to experiments/results/gmstefValEvidence.csv")
        return
    best = None
    for t100 in range(1, 100):
        t = t100 / 100
        pred = ev[["pair_id"]].assign(pred_label=((ev[col] >= t) & (ev[maskCol] == 1)).astype(int))
        m = evaluate(pred, split="val", method="grid")
        if best is None or m["f1"] > best[1] + 1e-12:
            best = (t, m["f1"])
    t = best[0]
    X = diag.upper()
    pred = ev[["pair_id"]].assign(pred_label=((ev[col] >= t) & (ev[maskCol] == 1)).astype(int), score=ev[col])
    pred.to_csv(os.path.join(RESULTS_DIR, f"gmstef{X}ValPredictions.csv"), index=False, encoding=ENC)
    extra = {"a": ", no n-gram" if args.noNgram else "", "b": ", fixed sigma" if args.fixedSigma else "",
             "c": ", no status" if args.noStatus else "", "d": "",
             "e": (", no gates" if not gates else "") + (", no renormalise" if args.noRenormalise else "")}[diag]
    tag = f"P-{diag} ({label}{extra})"
    m = evaluate(pred, split="val", method=tag)
    report(m)
    settings = {"a": f"lexicon {lexicon.version}, char{args.ngramMin}-{args.ngramMax}{' off' if args.noNgram else ''}",
                "b": f"a0={args.defaultAccuracy:g}m, sigmaSite={spatial.siteScale}, "
                     f"{'fixed sigma' if args.fixedSigma else 'adaptive'}",
                "c": f"lambda={args.lambdaDays:g}d, {'status ignored' if args.noStatus else 'status-aware'}",
                "d": f"fields={','.join(context.fields)}",
                "e": f"modules {','.join(modules)}, w={args.weights}, kappa={args.kappa:g}, rho={args.rho:g}, "
                     f"gates={','.join(gates) or 'none'}{', no renormalise' if args.noRenormalise else ''}"}[diag]
    log(m, f"diagnostic: {col}>={t:g} picked on val, {settings}; not frozen")

    rows = m["rows"]
    wrong = rows[rows.true_label != rows.pred_label][["pair_id", "true_label", "pred_label", "pair_type"]]
    wrong = wrong.merge(ev.merge(val[["pair_id", "language_a", "language_b", "description_a",
                                      "description_b"]], on="pair_id"), on="pair_id")
    wrong["error"] = wrong.pred_label.map({1: "false positive", 0: "false negative"})
    wrong.to_csv(os.path.join(RESULTS_DIR, f"gmstef{X}ValErrors.csv"), index=False, encoding=ENC)
    with open(os.path.join(RESULTS_DIR, f"gmstef{X}Info.json"), "w", encoding="utf-8") as f:
        json.dump({"module": diag, "modulesRun": modules, "lexicon": lexicon.version,
                   "ngramMin": args.ngramMin, "ngramMax": args.ngramMax, "useNgram": not args.noNgram,
                   "defaultAccuracyM": args.defaultAccuracy, "sigmaSiteM": spatial.siteScale,
                   "adaptiveSpatial": not args.fixedSigma, "lambdaDays": args.lambdaDays,
                   "statusAware": not args.noStatus, "weights": weights, "kappa": args.kappa,
                   "rho": args.rho, "gates": list(gates), "renormalise": not args.noRenormalise,
                   "idfFittedOn": "train",
                   "diagnosticThreshold": t, "valF1": round(m["f1"], 4),
                   "note": "diagnostic only; parameters are tuned and frozen in weeks 13-14"}, f, indent=2)
    print(f"\nDiagnostic threshold {col} >= {t:g}. Wrong predictions: experiments/results/gmstef{X}ValErrors.csv")


def threeWay(ev, key, args, modules):
    """(f) diagnostic: choose theta_low/high on val under the review budget, report auto metrics."""
    df = ev.merge(key[["pair_id", "true_label", "pair_type"]], on="pair_id")
    fixed = args.thetaLow is not None and args.thetaHigh is not None
    if fixed:
        m = threeWayMetrics(df.S, df.E, df.true_label, args.thetaLow, args.thetaHigh, args.eMin)
    else:
        try:
            m = chooseThresholds(df.S, df.E, df.true_label, eMin=args.eMin, beta=args.beta)
        except ValueError as err:
            raise SystemExit(f"(f) {err}. Low-coverage pairs: {int((df.E < args.eMin).sum())} of {len(df)}")
    lo, hi = m["thetaLow"], m["thetaHigh"]
    dec = [decide(sc, cv, lo, hi, args.eMin) for sc, cv in zip(df.S, df.E)]
    df["decision"] = [d.label for d in dec]
    df["reason"] = [d.reason for d in dec]
    cols = ["pair_id", "true_label", "pair_type", "decision", "reason", "S", "E"] + \
           [c for c in ("T", "G", "M", "C", "gatesTriggered", "missingFeatures") if c in df.columns]
    df[cols].to_csv(os.path.join(RESULTS_DIR, "gmstefFValDecisions.csv"), index=False, encoding=ENC)

    print(f"\n=== P-f (three-way) on val ({m['n']} pairs) ===")
    print(f"  theta_low {lo:g}, theta_high {hi:g}, E_min {args.eMin:g}, review budget beta {args.beta:.0%}"
          f"{' (fixed)' if fixed else ' (chosen on val, diagnostic)'}")
    print(f"  Deferred to PHI: {m['nDeferred']} ({m['deferralRate']:.1%})  "
          f"[low coverage {m['nDeferredLowE']}, review band {m['nDeferredBand']}]  "
          f"real duplicates among them: {m['deferredPositives']}")
    print(f"  Automatic decisions: {m['nAuto']}  Precision {m['autoPrecision']:.3f}   "
          f"Recall {m['autoRecall']:.3f}   F1 {m['autoF1']:.3f}")
    print(f"  TP {m['tp']}  FP {m['fp']}  FN {m['fn']}  TN {m['tn']}  (automatic pairs only)")
    print("  Decisions by pair type:")
    for t, g in df.groupby("pair_type"):
        counts = g.decision.value_counts()
        print(f"    {t:15s} n={len(g):4d}  " + ", ".join(f"{k} {counts.get(k, 0)}" for k in
                                                         ("Duplicate", "Possible Duplicate", "Non-Duplicate")))

    # pairwise score for resultsLog: only automatic Duplicates are merged (deferred = not merged)
    pred = df[["pair_id"]].assign(pred_label=(df.decision == "Duplicate").astype(int), score=df.S)
    pm = evaluate(pred, split="val", method="P-f (auto merges only)")
    log(pm, f"diagnostic: thetaLow={lo:g} thetaHigh={hi:g} eMin={args.eMin:g} beta={args.beta:g}, "
            f"deferred {m['deferralRate']:.1%} counted as not merged; not frozen")
    path = os.path.join(RESULTS_DIR, "threeWayLog.csv")
    row = {"time": pd.Timestamp.now().isoformat(timespec="seconds"), "split": "val",
           "modules": ",".join(modules), "weights": args.weights, "kappa": args.kappa, "rho": args.rho,
           "gates": args.gates, **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in m.items()},
           "chosenOnVal": not fixed}
    pd.DataFrame([row]).to_csv(path, mode="a", index=False, encoding=ENC, header=not os.path.exists(path))
    print("\nDecisions: experiments/results/gmstefFValDecisions.csv ; log: experiments/results/threeWayLog.csv")


if __name__ == "__main__":
    main()

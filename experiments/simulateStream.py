"""
DengueFusion - stream simulator for module (g): feed reports one by one in time order, as if they
arrived live, let the ClusterStore build incident clusters, then score the clusters.

  - reports: every report of the chosen split (default val), in reported_at order
  - true incident of each report: its site_id from answer_key.csv (site_id_a / site_id_b)
  - CCN (IDFs) is fitted on the TRAIN split only
  - Scores: B-cubed precision / recall / F1, decisions, comparisons per report (mean, max) with and
    without blocking, time per report, and blocking recall (share of true same-site pairs, later
    report vs an earlier one, that land in the 3 x 3 geohash cells and the 3 * lambda window)

Run from the repo root (C:\\denguefusion):
  python experiments\\simulateStream.py                       # val, blocking on, deferred -> new cluster
  python experiments\\simulateStream.py --deferPolicy oracle  # a perfect PHI resolves every deferral
  python experiments\\simulateStream.py --noBlocking          # ablation A5-style: compare with every cluster
Options: --thetaLow 0.23 --thetaHigh 0.45 (from the (f) diagnostic) --phi 0.5 --eMin 0.5 --lambdaDays 7
         --weights 0.35,0.30,0.20,0.15 --kappa 3 --rho 0.5 --split train|val
The test split is NOT allowed here until the final run (weeks 17-18).

Outputs: experiments/results/streamVal.csv (one row per report), experiments/results/streamLog.csv
"""
import argparse, os, sys, time

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "experiments"))
from evaluate import RESULTS_DIR, DEFAULT_SPLITS, DEFAULT_KEY  # noqa: E402
from runEngine import reportsOf, DEFAULT_LEXICON  # noqa: E402
from engine.ccn import Ccn  # noqa: E402
from engine.cluster import ClusterStore, bcubed  # noqa: E402
from engine.context import Context  # noqa: E402
from engine.fusion import FEATURES, Fusion  # noqa: E402
from engine.geohash import encode, neighbours  # noqa: E402
from engine.lexicon import Lexicon  # noqa: E402
from engine.pipeline import Gmstef  # noqa: E402
from engine.spatial import Spatial  # noqa: E402
from engine.temporal import Temporal  # noqa: E402

ENC = "utf-8-sig"


def truthOf(pairs, key):
    k = pairs[["pair_id", "report_id_a", "report_id_b"]].merge(key[["pair_id", "site_id_a", "site_id_b"]], on="pair_id")
    out = {}
    for s in ("a", "b"):
        for rid, site in zip(k[f"report_id_{s}"], k[f"site_id_{s}"]):
            if out.setdefault(rid, site) != site:
                raise SystemExit(f"report {rid} has two site ids in the answer key")
    return out


def blockingRecall(reps, truth, lam, precision=7):
    """Share of true same-site pairs (later vs earlier report) that blocking would retrieve."""
    bySite = {}
    for rid, site in truth.items():
        bySite.setdefault(site, []).append(reps[rid])
    found = total = 0
    for members in bySite.values():
        members = sorted(members, key=lambda r: r.reportedAt)
        for j in range(1, len(members)):
            r = members[j]
            cells = neighbours(encode(r.lat, r.lon, precision))
            for q in members[:j]:
                total += 1
                days = abs((r.reportedAt - q.reportedAt).total_seconds()) / 86400
                found += encode(q.lat, q.lon, precision) in cells and days <= 3 * lam
    return found / total if total else 1.0, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="val", choices=["train", "val"])
    ap.add_argument("--splits", default=DEFAULT_SPLITS)
    ap.add_argument("--lexicon", default=DEFAULT_LEXICON)
    ap.add_argument("--thetaLow", type=float, default=0.23)
    ap.add_argument("--thetaHigh", type=float, default=0.45)
    ap.add_argument("--phi", type=float, default=0.5)
    ap.add_argument("--eMin", type=float, default=0.5)
    ap.add_argument("--lambdaDays", type=float, default=7.0)
    ap.add_argument("--weights", default="0.35,0.30,0.20,0.15")
    ap.add_argument("--kappa", type=float, default=3.0)
    ap.add_argument("--rho", type=float, default=0.5)
    ap.add_argument("--noBlocking", action="store_true", help="compare every new report with every cluster")
    ap.add_argument("--deferPolicy", default="new", choices=["new", "oracle"],
                    help="deferred reports: new cluster, or a perfect PHI decides")
    args = ap.parse_args()
    os.makedirs(RESULTS_DIR, exist_ok=True)

    train = pd.read_csv(os.path.join(args.splits, "train.csv"), encoding=ENC)
    pairs = pd.read_csv(os.path.join(args.splits, f"{args.split}.csv"), encoding=ENC)
    key = pd.read_csv(DEFAULT_KEY, encoding=ENC)
    ccn = Ccn(Lexicon.load(args.lexicon)).fit(reportsOf(train).values())
    reps = reportsOf(pairs)
    truth = truthOf(pairs, key)
    weights = dict(zip(FEATURES, (float(x) for x in args.weights.split(","))))
    engine = Gmstef(ccn, Spatial(), Temporal(lam=args.lambdaDays), Context(),
                    Fusion(weights=weights, kappa=args.kappa, rho=args.rho))
    store = ClusterStore(engine.compare, args.thetaLow, args.thetaHigh, eMin=args.eMin, phi=args.phi,
                         lam=args.lambdaDays, blocking=not args.noBlocking)

    resolve = None
    if args.deferPolicy == "oracle":
        def resolve(r, cid):   # a perfect PHI: merge only if the cluster's first report is the same site
            return truth[store.clusters[cid].members[0].reportId] == truth[r.reportId]

    stream = sorted(reps.values(), key=lambda r: (r.reportedAt, r.reportId))
    rows, times = [], []
    for r in stream:
        t0 = time.perf_counter()
        a = store.process(r, resolveDeferred=resolve)
        times.append(time.perf_counter() - t0)
        rows.append({"reportId": r.reportId, "reportedAt": r.reportedAt, "trueSite": truth[r.reportId],
                     "clusterId": a.clusterId, "decision": a.decision, "candidateCluster": a.candidateId,
                     "S": round(a.score, 4), "E": round(a.coverage, 4), "fK": round(a.linkFraction, 3),
                     "candidates": a.candidates, "comparisons": a.comparisons, "reason": a.reason,
                     "description": r.rawText})
    out = pd.DataFrame(rows)
    out.to_csv(os.path.join(RESULTS_DIR, f"stream{args.split.capitalize()}.csv"), index=False, encoding=ENC)

    p, rc, f1 = bcubed(dict(zip(out.reportId, out.clusterId)), truth)
    br, nTrue = blockingRecall(reps, truth, args.lambdaDays)
    comps = out.comparisons.to_numpy()
    dec = out.decision.value_counts()
    nSites, nClusters = len(set(truth.values())), out.clusterId.nunique()
    print(f"=== Stream simulation on {args.split}: {len(out)} reports, {nSites} true incidents ===")
    print(f"  theta_low {args.thetaLow:g}, theta_high {args.thetaHigh:g}, phi {args.phi:g}, E_min {args.eMin:g}, "
          f"lambda {args.lambdaDays:g} d, blocking {'off' if args.noBlocking else 'on'}, deferred -> {args.deferPolicy}")
    print("  Decisions: " + ", ".join(f"{k} {dec.get(k, 0)}" for k in ("Duplicate", "Possible Duplicate", "Non-Duplicate")))
    print(f"  Clusters made: {nClusters} (true {nSites})")
    print(f"  B-cubed  Precision {p:.3f}   Recall {rc:.3f}   F1 {f1:.3f}")
    print(f"  Comparisons per report: mean {comps.mean():.2f}, max {comps.max()}, total {comps.sum()} "
          f"(all-pairs would be {len(out) * (len(out) - 1) // 2})")
    print(f"  Time per report: mean {1000 * np.mean(times):.2f} ms, 95th percentile {1000 * np.percentile(times, 95):.2f} ms")
    print(f"  Blocking recall: {br:.3f} of {nTrue} true same-site (later, earlier) pairs fall in the 3x3 cells "
          f"and the {3 * args.lambdaDays:g}-day window")

    log = {"time": pd.Timestamp.now().isoformat(timespec="seconds"), "split": args.split,
           "reports": len(out), "trueIncidents": nSites, "clusters": nClusters,
           "bcubedP": round(p, 4), "bcubedR": round(rc, 4), "bcubedF1": round(f1, 4),
           "duplicate": int(dec.get("Duplicate", 0)), "possible": int(dec.get("Possible Duplicate", 0)),
           "nonDuplicate": int(dec.get("Non-Duplicate", 0)), "meanComparisons": round(float(comps.mean()), 3),
           "maxComparisons": int(comps.max()), "meanMs": round(1000 * float(np.mean(times)), 3),
           "p95Ms": round(1000 * float(np.percentile(times, 95)), 3), "blockingRecall": round(br, 4),
           "thetaLow": args.thetaLow, "thetaHigh": args.thetaHigh, "phi": args.phi, "eMin": args.eMin,
           "lambdaDays": args.lambdaDays, "weights": args.weights, "blocking": not args.noBlocking,
           "deferPolicy": args.deferPolicy, "note": "diagnostic; parameters not frozen"}
    path = os.path.join(RESULTS_DIR, "streamLog.csv")
    pd.DataFrame([log]).to_csv(path, mode="a", index=False, encoding=ENC, header=not os.path.exists(path))
    print(f"\nPer report: experiments/results/stream{args.split.capitalize()}.csv ; log: experiments/results/streamLog.csv")


if __name__ == "__main__":
    main()

"""
DengueFusion - split candidate pairs into train / validation / test BY INCIDENT.

What is an "incident" here?
  Reports that are linked to each other through candidate pairs form one group
  (a connected component: if A-B and B-C are pairs, A, B, C are one incident).
  All pairs of one incident go to the SAME split, so no report ever appears in
  two splits -> no leakage between train, validation and test.
  The grouping uses only pairs_to_label.csv (no labels), so it also works on
  real data later.

Outputs (in data/dummy/splits/ by default):
  train.csv, val.csv            - pairs for building / tuning methods
  testSealed/test.csv          - sealed test pairs: do NOT open until the end
  splitAssignment.csv          - pair_id, incident_id, split (used by evaluate.py)
  splitManifest.json           - sizes, seed, and a SHA-256 hash of the test file

Run from the repo root (C:\\denguefusion):
  python experiments\\splitData.py
Options:
  --pairs data\\dummy\\pairs_to_label.csv --out data\\dummy\\splits --seed 42
  --ratios 0.70 0.15 0.15
"""
import argparse, hashlib, json, os, random
from datetime import datetime

import pandas as pd

ENC = "utf-8-sig"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def incidents(pairs):
    """Union-find over report ids -> incident id for every pair."""
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in zip(pairs["report_id_a"], pairs["report_id_b"]):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    roots = pairs["report_id_a"].map(find)
    # stable, readable ids: I0001, I0002 ... in order of first appearance
    ids = {r: f"I{i:04d}" for i, r in enumerate(dict.fromkeys(roots), 1)}
    return roots.map(ids)


def assign(sizes, ratios, seed):
    """Greedy: shuffle incidents, biggest first, put each in the split that is
    furthest below its target size. Keeps the ratios close even with a few
    big incidents."""
    rng = random.Random(seed)
    items = list(sizes.items())
    rng.shuffle(items)
    items.sort(key=lambda kv: -kv[1])  # stable sort keeps the shuffle for ties
    total = sum(sizes.values())
    names = ["train", "val", "test"]
    target = {n: r * total for n, r in zip(names, ratios)}
    have = {n: 0 for n in names}
    out = {}
    for inc, n in items:
        best = max(names, key=lambda s: (target[s] - have[s]) / target[s])
        out[inc] = best
        have[best] += n
    return out


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", default=os.path.join(ROOT, "data", "dummy", "pairs_to_label.csv"))
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "dummy", "splits"))
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--ratios", type=float, nargs=3, default=[0.70, 0.15, 0.15])
    ap.add_argument("--force", action="store_true", help="overwrite an existing split")
    args = ap.parse_args()

    testDir = os.path.join(args.out, "testSealed")
    if os.path.exists(os.path.join(args.out, "splitManifest.json")) and not args.force:
        raise SystemExit("A split already exists in %s. Re-splitting would change the sealed "
                         "test set. Use --force only if you really mean it." % args.out)

    pairs = pd.read_csv(args.pairs, encoding=ENC)
    pairs["incident_id"] = incidents(pairs)
    splitOf = assign(pairs["incident_id"].value_counts().to_dict(), args.ratios, args.seed)
    pairs["split"] = pairs["incident_id"].map(splitOf)

    # leakage check: no report may sit in two splits
    long = pd.concat([pairs[["report_id_a", "split"]].rename(columns={"report_id_a": "r"}),
                      pairs[["report_id_b", "split"]].rename(columns={"report_id_b": "r"})])
    leaks = long.groupby("r")["split"].nunique()
    assert (leaks == 1).all(), "leakage: some reports appear in more than one split"

    os.makedirs(testDir, exist_ok=True)
    cols = [c for c in pairs.columns if c not in ("split",)]
    pairs.loc[pairs.split == "train", cols].to_csv(os.path.join(args.out, "train.csv"), index=False, encoding=ENC)
    pairs.loc[pairs.split == "val", cols].to_csv(os.path.join(args.out, "val.csv"), index=False, encoding=ENC)
    testPath = os.path.join(testDir, "test.csv")
    pairs.loc[pairs.split == "test", cols].to_csv(testPath, index=False, encoding=ENC)
    pairs[["pair_id", "incident_id", "split"]].to_csv(
        os.path.join(args.out, "splitAssignment.csv"), index=False, encoding=ENC)
    with open(os.path.join(testDir, "README.txt"), "w", encoding="utf-8") as f:
        f.write("SEALED TEST SET. Do not open, inspect or tune on this file.\n"
                "Use it once, at the very end, with: python experiments\\evaluate.py ... --split test --unsealTest\n")

    summary = {}
    for s in ["train", "val", "test"]:
        part = pairs[pairs.split == s]
        summary[s] = {"pairs": int(len(part)), "incidents": int(part.incident_id.nunique()),
                      "share": round(len(part) / len(pairs), 3)}
    manifest = {"created": datetime.now().isoformat(timespec="seconds"), "seed": args.seed,
                "ratios": args.ratios, "source": os.path.relpath(args.pairs, ROOT),
                "totalPairs": int(len(pairs)), "totalIncidents": int(pairs.incident_id.nunique()),
                "splits": summary, "testSha256": sha256(testPath)}
    with open(os.path.join(args.out, "splitManifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    print(f"Total: {len(pairs)} pairs in {manifest['totalIncidents']} incidents")
    for s, v in summary.items():
        print(f"  {s:5s}: {v['pairs']:5d} pairs  {v['incidents']:4d} incidents  ({v['share']:.1%})")
    print("Leakage check passed: no report is in two splits.")
    print(f"Written to {args.out}")


if __name__ == "__main__":
    main()

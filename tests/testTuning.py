"""
Unit tests for experiments/tuneAll.py (weeks 13-14): grid sizes, equal-budget sampling, tie rules,
and that the vectorised S used for tuning equals engine.compare() for the same settings.
"""
import os, sys, unittest
from datetime import datetime

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "experiments"))
import tuneAll as ta  # noqa: E402
from engine.ccn import Ccn  # noqa: E402
from engine.config import buildEngine  # noqa: E402
from engine.lexicon import Lexicon  # noqa: E402
from engine.preprocess import makeReport  # noqa: E402

LEXICON = os.path.join(ROOT, "lexicon", "bsclV1.csv")


class TestGrids(unittest.TestCase):
    def testWeightGridSizes(self):
        # 3 weights summing to 0.85 in 0.05 steps: 17 units in 3 parts = C(19, 2) = 171
        ws = ta.weightSets(["T", "G", "M"], 0.85, fixed={"C": 0.15})
        self.assertEqual(len(ws), 171)
        self.assertTrue(all(abs(sum(w.values()) - 1) < 1e-9 for w in ws))
        # 4 weights summing to 1: 20 units in 4 parts = C(23, 3) = 1771
        self.assertEqual(len(ta.weightSets(["T", "G", "M", "C"], 1.0)), 1771)

    def testEngineGridSize(self):
        # 171 weights x 27 sigma_site x 3 kappa x 5 lambda x 3 rho = 207,765
        self.assertEqual(len(ta.engineGrid(ta.ENGINE_VARIANTS["P"], cAvailable=False)), 207765)
        # A4 has no gates, so kappa and rho are not searched: 171 x 27 x 5
        self.assertEqual(len(ta.engineGrid(ta.ENGINE_VARIANTS["A4"], cAvailable=False)), 23085)

    def testNgramGrid(self):
        self.assertEqual(len(ta.NGRAM_GRID), 14)
        self.assertIn((2, 4), ta.NGRAM_GRID)
        self.assertTrue(all(lo <= hi for lo, hi in ta.NGRAM_GRID))

    def testSnapKeepsSum(self):
        w = ta.snap({"T": 0.35, "G": 0.30, "M": 0.20})   # 0.41, 0.35, 0.24 -> 0.40, 0.35, 0.25
        self.assertEqual(w, {"T": 0.4, "G": 0.35, "M": 0.25})


class TestBudget(unittest.TestCase):
    def testSmallGridIsSearchedFully(self):
        grid = [{"x": i} for i in range(10)]
        trials, sampled = ta.sampleTrials(grid, 2000, {"x": 3})
        self.assertFalse(sampled)
        self.assertEqual(trials, grid)

    def testBigGridIsSampledWithReference(self):
        grid = [{"x": i} for i in range(5000)]
        t1, sampled = ta.sampleTrials(grid, 100, {"x": 4321})
        t2, _ = ta.sampleTrials(grid, 100, {"x": 4321})
        self.assertTrue(sampled)
        self.assertEqual(len(t1), 100)
        self.assertEqual(t1[0], {"x": 4321})
        self.assertEqual(len({d["x"] for d in t1}), 100)   # no repeats
        self.assertEqual(t1, t2)                           # same seed -> same trials


class TestTies(unittest.TestCase):
    def testHigherThresholdOnTie(self):
        self.assertEqual(ta.bestColumn(np.array([0.5, 0.9, 0.9, 0.7])), 2)

    def testClosestToReferenceOnTie(self):
        rows = [{"params": {"kappa": 2.0}, "f1": 0.9, "threshold": 0.5},
                {"params": {"kappa": 3.0}, "f1": 0.9, "threshold": 0.4},
                {"params": {"kappa": 4.0}, "f1": 0.8, "threshold": 0.6}]
        best = ta.pickBest(rows, {"kappa": 3.0}, {"kappa": 2.0})
        self.assertEqual(best["params"]["kappa"], 3.0)

    def testF1Matrix(self):
        y = np.array([1, 1, 0, 0])
        S = np.array([[0.9, 0.6, 0.55, 0.1]])
        f1, p, r = ta.f1Matrix(y, S, np.array([0.5, 0.58]))
        self.assertAlmostEqual(f1[0, 0], 0.8)     # TP 2, FP 1 -> P 2/3, R 1 -> F1 0.8
        self.assertAlmostEqual(f1[0, 1], 1.0)


class TestVectorisedMatchesEngine(unittest.TestCase):
    def setUp(self):
        t = pd.Timestamp
        self.reps = {
            "R1": makeReport("R1", "පන්සල ළඟ ටයර් වල වතුර පිරිලා", lang="si", lat=6.9000, lon=79.8600,
                             reportedAt=t("2025-06-01 08:00")),
            "R2": makeReport("R2", "water in old tyres near the temple", lang="en", lat=6.9002, lon=79.8601,
                             reportedAt=t("2025-06-04 10:00"), accuracyM=12.0),
            "R3": makeReport("R3", "garbage piled along the canal", lang="en", lat=6.9030, lon=79.8650,
                             reportedAt=t("2025-06-20 10:00"), status="Cleared",
                             closedAt=t("2025-06-21 09:00")),
            "R4": makeReport("R4", "flower pot trays full of water", lang="en", lat=6.9031, lon=79.8651,
                             reportedAt=t("2025-06-25 10:00")),
        }
        self.pairs = pd.DataFrame({"pair_id": ["X1", "X2", "X3", "X4"], "report_id_a": ["R1", "R1", "R3", "R2"],
                                   "report_id_b": ["R2", "R3", "R4", "R4"]})
        self.lex = Lexicon.load(LEXICON)
        dev = list(self.reps.values())
        self.tab = ta.pairTable(self.pairs, self.reps, Ccn(self.lex).fit(dev), Ccn(self.lex, textMode="tfidf").fit(dev))

    def testEveryVariant(self):
        p = {"weights": {"T": 0.4, "G": 0.25, "M": 0.2, "C": 0.15},
             "sigmaSiteM": {"point": 3.0, "property": 30.0, "large": 75.0}, "fixedSigmaM": 25.0,
             "lambdaDays": 5.0, "kappa": 2.0, "rho": 0.75}
        for name, variant in ta.ENGINE_VARIANTS.items():
            S, _ = ta.scoresOf(self.tab, variant, p)
            eng = buildEngine(ta.engineCfg(variant, p, 0.5), self.lex, list(self.reps.values()))
            want = [eng.compare(self.reps[a], self.reps[b]).score
                    for a, b in zip(self.pairs.report_id_a, self.pairs.report_id_b)]
            np.testing.assert_allclose(S, want, atol=1e-12, err_msg=name)

    def testStatusResetOnlyWhenAware(self):
        p = {"weights": {"T": 0.35, "G": 0.30, "M": 0.20, "C": 0.15}, "sigmaSiteM": dict(ta.SITE_SCALE_M),
             "lambdaDays": 7.0, "kappa": 3.0, "rho": 0.5}
        sP, _ = ta.scoresOf(self.tab, ta.ENGINE_VARIANTS["P"], p)
        sA3, _ = ta.scoresOf(self.tab, ta.ENGINE_VARIANTS["A3"], p)
        self.assertEqual(sP[2], 0.0)        # R3 cleared before R4 -> status gate
        self.assertGreater(sA3[2], 0.0)     # A3 ignores status


if __name__ == "__main__":
    unittest.main()

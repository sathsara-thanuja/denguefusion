"""
Unit tests for experiments/finalTest.py (weeks 17-18): the statistics are checked on hand-made
cases, so the final numbers do not depend on untested code. The test split is not read here.
"""
import os, sys, unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "experiments"))
import finalTest as ft  # noqa: E402


class TestStats(unittest.TestCase):
    def testPrf(self):
        y = [1, 1, 1, 0, 0]
        p = [1, 1, 0, 1, 0]          # TP 2, FP 1, FN 1
        prec, rec, f1 = ft.prf(y, p)
        self.assertAlmostEqual(prec, 2 / 3)
        self.assertAlmostEqual(rec, 2 / 3)
        self.assertAlmostEqual(f1, 2 / 3)
        self.assertEqual(ft.prf([1, 0], [0, 0])[2], 0.0)

    def testMcnemarExact(self):
        y = np.array([1] * 10)
        a = np.array([1] * 10)
        b = np.array([0] * 8 + [1] * 2)      # A right, B wrong on 8; never the other way
        bb, cc, p = ft.mcnemar(y, a, b)
        self.assertEqual((bb, cc), (8, 0))
        self.assertAlmostEqual(p, 2 / 2 ** 8)   # two-sided exact binomial
        self.assertEqual(ft.mcnemar(y, a, a)[2], 1.0)
        # b = c gives p = 1
        self.assertAlmostEqual(ft.mcnemar([1, 1], [1, 0], [0, 1])[2], 1.0)

    def testBootstrapIdenticalMethods(self):
        rng = np.random.default_rng(0)
        y = rng.integers(0, 2, 60)
        p = rng.integers(0, 2, 60)
        d, lo, hi = ft.bootstrapF1Diff(y, p, p, n=200)
        self.assertEqual((d, lo, hi), (0.0, 0.0, 0.0))
        g = np.repeat(np.arange(12), 5)
        self.assertEqual(ft.bootstrapF1Diff(y, p, p, n=50, groups=g), (0.0, 0.0, 0.0))

    def testBootstrapPerfectVsWorse(self):
        y = np.array([1, 0] * 30)
        good = y.copy()
        bad = y.copy(); bad[:10] = 1 - bad[:10]
        d, lo, hi = ft.bootstrapF1Diff(y, good, bad, n=500, seed=1)
        self.assertGreater(d, 0)
        self.assertLessEqual(lo, d)
        self.assertGreaterEqual(hi, d)
        self.assertGreater(lo, 0)   # always at least as good, usually better

    def testAveragePrecision(self):
        self.assertAlmostEqual(ft.averagePrecision([1, 1, 0, 0], [0.9, 0.8, 0.2, 0.1]), 1.0)
        # ranking 1, 0, 1: AP = (1/1 + 2/3) / 2
        self.assertAlmostEqual(ft.averagePrecision([1, 0, 1], [0.9, 0.5, 0.1]), (1 + 2 / 3) / 2)
        # all tied: AP = share of positives
        self.assertAlmostEqual(ft.averagePrecision([1, 0, 0, 1], [0.5] * 4), 0.5)

    def testComponents(self):
        c = ft.components(["a", "b", "c", "d"], [("a", "b"), ("b", "c")])
        self.assertEqual(c["a"], c["c"])
        self.assertNotEqual(c["a"], c["d"])

    def testDeferralEnvelope(self):
        S = np.array([0.9, 0.8, 0.5, 0.45, 0.2, 0.1])
        E = np.ones(6)
        y = np.array([1, 1, 1, 0, 0, 0])
        env = ft.deferralEnvelope(S, E, y, [0.5], levels=(0.0, 0.2, 0.5))
        self.assertEqual(env[0]["deferralRate"], 0.0)
        self.assertEqual(env[0]["autoF1"], 1.0)    # theta 0.46 separates perfectly with no deferral
        self.assertTrue(all(r["autoF1"] >= env[0]["autoF1"] for r in env))   # more budget never hurts
        # low coverage pairs are always deferred
        env2 = ft.deferralEnvelope(S, np.array([1, 1, 1, 1, 0, 0]), y, [0.5], levels=(0.0, 0.4))
        self.assertIsNone(env2[0]["autoF1"])
        self.assertAlmostEqual(env2[1]["deferralRate"], 2 / 6, places=4)


if __name__ == "__main__":
    unittest.main()

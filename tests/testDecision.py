"""
Unit tests for engine/decision.py, module (f). Expected values worked out by hand in comments.
"""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine.decision import (DUPLICATE, NON_DUPLICATE, POSSIBLE, chooseThresholds,  # noqa: E402
                             decide, threeWayMetrics)

# six pairs used below (all with E = 1)
S = [0.9, 0.8, 0.6, 0.5, 0.3, 0.1]
Y = [1, 1, 0, 1, 0, 0]
E = [1.0] * 6
GRID = [0.2, 0.4, 0.55, 0.7, 0.85]


class TestDecide(unittest.TestCase):
    def testBands(self):
        # theta_low 0.5, theta_high 0.8, E_min 0.5
        self.assertEqual(decide(0.84, 1.0, 0.5, 0.8).label, DUPLICATE)
        self.assertEqual(decide(0.80, 1.0, 0.5, 0.8).label, DUPLICATE)        # boundary: >= theta_high
        self.assertEqual(decide(0.78, 1.0, 0.5, 0.8).label, POSSIBLE)         # proposal Figure 3.10: 0.78 < 0.80
        self.assertEqual(decide(0.50, 1.0, 0.5, 0.8).label, POSSIBLE)         # boundary: >= theta_low
        self.assertEqual(decide(0.49, 1.0, 0.5, 0.8).label, NON_DUPLICATE)

    def testLowCoverageDefersEvenHighScore(self):
        # R-1037 in Figure 3.9: high score but GPS missing -> E = 0.70 ; with E_min = 0.75 -> defer
        d = decide(0.95, 0.70, 0.5, 0.8, eMin=0.75)
        self.assertEqual((d.label, d.deferred), (POSSIBLE, True))
        self.assertIn("insufficient evidence", d.reason)

    def testCoverageEqualToEMinIsNotDeferred(self):
        self.assertEqual(decide(0.95, 0.5, 0.5, 0.8, eMin=0.5).label, DUPLICATE)

    def testSingleThresholdWhenLowEqualsHigh(self):
        self.assertEqual(decide(0.6, 1.0, 0.6, 0.6).label, DUPLICATE)
        self.assertEqual(decide(0.59, 1.0, 0.6, 0.6).label, NON_DUPLICATE)

    def testBadThresholds(self):
        with self.assertRaises(ValueError):
            decide(0.5, 1.0, 0.8, 0.5)


class TestMetrics(unittest.TestCase):
    def testHandExample(self):
        # theta_low 0.4, theta_high 0.7 : 0.9, 0.8 -> Duplicate (both y=1: TP 2)
        #   0.6, 0.5 -> deferred (2 of 6 = 0.3333) ; 0.3, 0.1 -> Non-Duplicate (both y=0: TN 2)
        # auto precision 1, recall 1, F1 1 ; one deferred pair is a real duplicate (0.5)
        m = threeWayMetrics(S, E, Y, 0.4, 0.7)
        self.assertEqual((m["tp"], m["fp"], m["fn"], m["tn"]), (2, 0, 0, 2))
        self.assertAlmostEqual(m["deferralRate"], 1 / 3, places=12)
        self.assertEqual(m["autoF1"], 1.0)
        self.assertEqual((m["nDeferredBand"], m["deferredPositives"]), (2, 1))

    def testLowCoverageCountsAsDeferred(self):
        # pair 1 (S 0.9) has E = 0.3 < 0.5 -> deferred ; others as in testHandExample
        # auto: TP 1 (0.8), TN 2 ; deferred 3 of 6 = 0.5
        m = threeWayMetrics(S, [0.3, 1, 1, 1, 1, 1], Y, 0.4, 0.7)
        self.assertEqual((m["nDeferredLowE"], m["nDeferred"], m["tp"]), (1, 3, 1))
        self.assertAlmostEqual(m["deferralRate"], 0.5, places=12)

    def testNoPositiveDecisions(self):
        # theta_high above every score: no Duplicate -> precision 0 by definition, F1 0
        m = threeWayMetrics(S, E, Y, 0.95, 0.95)
        self.assertEqual(m["autoF1"], 0.0)


class TestChooseThresholds(unittest.TestCase):
    def testBestUnderBudgetOneThird(self):
        # beta = 1/3 (at most 2 of 6 deferred). (0.4, 0.7) gives auto F1 = 1 with 2 deferred.
        # Every other grid pair either has F1 < 1, e.g. (0.55, 0.7): 0.5 auto Non -> FN -> F1 = 0.8,
        # or defers too much, e.g. (0.2, 0.7): 3 of 6 deferred > 1/3.
        m = chooseThresholds(S, E, Y, beta=1 / 3, grid=GRID)
        self.assertEqual((m["thetaLow"], m["thetaHigh"]), (0.4, 0.7))
        self.assertEqual(m["autoF1"], 1.0)

    def testZeroBudgetIsBinary(self):
        # beta = 0 forces theta_low = theta_high. Single thresholds:
        #   0.2: TP 3, FP 2 -> P 0.6,  R 1     -> F1 0.75
        #   0.4: TP 3, FP 1 -> P 0.75, R 1     -> F1 6/7 = 0.857143   <- best
        #   0.55: TP 2, FP 1, FN 1             -> F1 0.666667
        #   0.7: TP 2, FN 1 -> P 1, R 2/3      -> F1 0.8
        m = chooseThresholds(S, E, Y, beta=0.0, grid=GRID)
        self.assertEqual((m["thetaLow"], m["thetaHigh"]), (0.4, 0.4))
        self.assertAlmostEqual(m["autoF1"], 6 / 7, places=12)
        self.assertEqual(m["deferralRate"], 0.0)

    def testImpossibleBudget(self):
        # every pair has E < E_min -> 100% deferred whatever the thresholds
        with self.assertRaises(ValueError):
            chooseThresholds(S, [0.1] * 6, Y, beta=0.2, grid=GRID)


if __name__ == "__main__":
    unittest.main()

"""
Unit tests for engine/temporal.py, module (c). Expected numbers are worked out by hand in the
comments (lambda = 7 days unless stated).
"""
import math, os, sys, unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine.report import Report  # noqa: E402
from engine.temporal import Temporal, decay, deltaDays, isStatusReset  # noqa: E402

T0 = datetime(2025, 6, 1, 8, 0)


def rep(rid, at=T0, status=None, closedAt=None):
    return Report(reportId=rid, reportedAt=at, status=status, closedAt=closedAt)


class TestDecay(unittest.TestCase):
    def testDeltaDays(self):
        # 3 days 12 hours = 3.5 days ; order does not matter
        self.assertAlmostEqual(deltaDays(T0, T0 + timedelta(days=3, hours=12)), 3.5, places=12)
        self.assertAlmostEqual(deltaDays(T0 + timedelta(days=3, hours=12), T0), 3.5, places=12)

    def testHalfLambda(self):
        # dt = 3.5, lambda = 7 -> exp(-0.5) = 0.606531
        self.assertAlmostEqual(decay(3.5, 7), 0.606531, places=6)

    def testOneLambda(self):
        # dt = lambda -> exp(-1) = 0.367879
        self.assertAlmostEqual(decay(7, 7), 0.367879, places=6)

    def testOtherLambda(self):
        # lambda = 14, dt = 7 -> exp(-0.5) = 0.606531
        self.assertAlmostEqual(decay(7, 14), 0.606531, places=6)

    def testZero(self):
        self.assertEqual(decay(0, 7), 1.0)

    def testBadLambda(self):
        with self.assertRaises(ValueError):
            decay(1, 0)
        with self.assertRaises(ValueError):
            Temporal(lam=-3)


class TestStatusReset(unittest.TestCase):
    def testClearedBeforeLaterReport(self):
        a = rep("A", T0, status="Cleared", closedAt=T0 + timedelta(days=2))
        b = rep("B", T0 + timedelta(days=3))
        self.assertTrue(isStatusReset(a, b))

    def testClearedAfterLaterReport(self):
        # closed on day 4, the other report came on day 3 -> same open incident, no reset
        a = rep("A", T0, status="Cleared", closedAt=T0 + timedelta(days=4))
        b = rep("B", T0 + timedelta(days=3))
        self.assertFalse(isStatusReset(a, b))

    def testNotClearedStatus(self):
        a = rep("A", T0, status="Site inspected", closedAt=T0 + timedelta(days=1))
        self.assertFalse(isStatusReset(a, rep("B", T0 + timedelta(days=3))))

    def testClearedWithoutCloseTime(self):
        self.assertFalse(isStatusReset(rep("A", T0, status="Cleared"), rep("B", T0 + timedelta(days=3))))


class TestTemporalEvidence(unittest.TestCase):
    def setUp(self):
        self.tm = Temporal()  # lambda = 7

    def testProposalExample(self):
        # Figure 3.10: 2 h 11 min apart = 131 / 1440 = 0.090972 days
        # M = exp(-0.090972 / 7) = exp(-0.012996) = 0.987088  (proposal rounds to 0.99)
        ev = self.tm.evidence(rep("A", T0), rep("B", T0 + timedelta(hours=2, minutes=11)))
        self.assertEqual(ev.mask, 1)
        self.assertAlmostEqual(ev.details["deltaDays"], 0.090972, places=6)
        self.assertAlmostEqual(ev.score, 0.987088, places=6)

    def testSixHours(self):
        # 6 h = 0.25 days -> exp(-0.25 / 7) = exp(-0.035714) = 0.964916
        ev = self.tm.evidence(rep("A", T0 + timedelta(hours=6)), rep("B", T0))
        self.assertAlmostEqual(ev.score, 0.964916, places=6)
        self.assertEqual(ev.details["earlier"], "B")

    def testSameTimestamp(self):
        ev = self.tm.evidence(rep("A"), rep("B"))
        self.assertEqual((ev.score, ev.mask), (1.0, 1))

    def testStatusResetGivesZeroWithMaskOne(self):
        # 1 day apart would give exp(-1/7) = 0.866878, but A was cleared first -> M = 0, m_M = 1
        a = rep("A", T0, status="Cleared", closedAt=T0 + timedelta(hours=12))
        b = rep("B", T0 + timedelta(days=1))
        ev = self.tm.evidence(b, a)  # order of arguments does not matter
        self.assertEqual((ev.score, ev.mask), (0.0, 1))
        self.assertTrue(ev.details["statusReset"])

    def testLaterReportClearedDoesNotReset(self):
        # only the EARLIER report's closure counts
        a = rep("A", T0)
        b = rep("B", T0 + timedelta(days=1), status="Cleared", closedAt=T0 + timedelta(days=2))
        ev = self.tm.evidence(a, b)
        self.assertAlmostEqual(ev.score, math.exp(-1 / 7), places=12)
        self.assertFalse(ev.details["statusReset"])

    def testStatusAwareOff(self):
        # ablation: status ignored -> plain decay exp(-1/7) = 0.866878
        a = rep("A", T0, status="Cleared", closedAt=T0 + timedelta(hours=12))
        ev = Temporal(statusAware=False).evidence(a, rep("B", T0 + timedelta(days=1)))
        self.assertAlmostEqual(ev.score, 0.866878, places=6)

    def testMissingTimestamp(self):
        ev = self.tm.evidence(rep("A", None), rep("B"))
        self.assertEqual((ev.score, ev.mask), (0.0, 0))
        self.assertEqual(ev.details["reason"], "timestamp missing")


if __name__ == "__main__":
    unittest.main()

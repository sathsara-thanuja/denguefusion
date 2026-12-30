"""
Unit tests for engine/spatial.py, module (b). Expected numbers are worked out by hand in the
comments (exp = e^x). Points are put on the same longitude, so the Haversine distance is exactly
R * delta_lat (in radians): 1 metre = 1 / 111194.92664 degrees of latitude.
"""
import math, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine.report import Report  # noqa: E402
from engine.spatial import (Spatial, haversine, kernel, pairSigma, pairSiteClass,  # noqa: E402
                            siteClassOf)

M_PER_DEG = 6371000 * math.pi / 180   # 111194.92664 m per degree of latitude
LAT, LON = 6.9, 79.9


def rep(rid, metresNorth=0.0, acc=None, concepts=(), siteClass=None, lat=LAT, lon=LON):
    return Report(reportId=rid, lat=None if lat is None else lat + metresNorth / M_PER_DEG, lon=lon,
                  accuracyM=acc, concepts=frozenset(concepts),
                  structured={"siteClass": siteClass} if siteClass else {})


class TestHaversine(unittest.TestCase):
    def testOneThousandthDegreeOfLatitude(self):
        # R * 0.001 * pi / 180 = 6371000 * 0.0000174533 = 111.194927 m
        self.assertAlmostEqual(haversine(6.9, 79.9, 6.901, 79.9), 111.194927, places=5)

    def testZeroDistance(self):
        self.assertEqual(haversine(6.9, 79.9, 6.9, 79.9), 0.0)

    def testSymmetric(self):
        self.assertAlmostEqual(haversine(6.85, 79.86, 6.87, 79.89), haversine(6.87, 79.89, 6.85, 79.86), places=9)


class TestKernel(unittest.TestCase):
    def testSigma(self):
        # sqrt(30^2 + 30^2 + 20^2) = sqrt(900 + 900 + 400) = sqrt(2200) = 46.904158
        self.assertAlmostEqual(pairSigma(30, 30, 20), 46.904158, places=5)

    def testKernelHandValue(self):
        # G = exp(-50^2 / (2 * 2200)) = exp(-2500 / 4400) = exp(-0.568182) = 0.566555
        self.assertAlmostEqual(kernel(50, math.sqrt(2200)), 0.566555, places=5)

    def testThreeSigma(self):
        # d = 3 sigma -> G = exp(-9 / 2) = exp(-4.5) = 0.011109
        self.assertAlmostEqual(kernel(30, 10), 0.011109, places=6)

    def testZeroDistanceIsOne(self):
        self.assertEqual(kernel(0, 12.5), 1.0)


class TestSiteClass(unittest.TestCase):
    def testFromConcepts(self):
        self.assertEqual(siteClassOf(rep("A", concepts={"CT_TYRE", "LM_SCHOOL"})), "large")
        self.assertEqual(siteClassOf(rep("A", concepts={"CT_TANK", "WC_LARVAE"})), "property")
        self.assertEqual(siteClassOf(rep("A", concepts={"CT_FLOWER_POT"})), "point")
        self.assertIsNone(siteClassOf(rep("A", concepts={"WC_RAIN"})))

    def testStructuredFieldWins(self):
        self.assertEqual(siteClassOf(rep("A", concepts={"LM_SCHOOL"}, siteClass="point")), "point")

    def testPairTakesLargerClass(self):
        self.assertEqual(pairSiteClass(rep("A", concepts={"CT_TYRE"}),
                                       rep("B", concepts={"CT_TYRE", "LM_SCHOOL"})), "large")

    def testPairDefaultIsProperty(self):
        self.assertEqual(pairSiteClass(rep("A"), rep("B")), "property")


class TestSpatialEvidence(unittest.TestCase):
    def setUp(self):
        self.sp = Spatial()

    def testDefaultAccuracyAndProperty(self):
        # no accuracy -> a_0 = 30 m for both, no concepts -> property (20 m)
        # sigma^2 = 900 + 900 + 400 = 2200 ; d = 50 m ; G = exp(-2500/4400) = 0.566555
        ev = self.sp.evidence(rep("A"), rep("B", metresNorth=50))
        self.assertEqual(ev.mask, 1)
        self.assertAlmostEqual(ev.details["distanceM"], 50.0, places=6)
        self.assertAlmostEqual(ev.score, 0.566555, places=5)
        self.assertTrue(ev.details["accuracyDefaulted"])
        self.assertEqual(ev.details["siteClass"], "property")

    def testImpreciseReadingsGetWiderTolerance(self):
        # both point sites (sigma_site = 5 m), 50 m apart
        # precise   a = 5, 5  : sigma^2 = 25 + 25 + 25 = 75      ; G = exp(-2500/150)  = exp(-16.667) = 5.8e-8
        # imprecise a = 40, 40: sigma^2 = 1600 + 1600 + 25 = 3225 ; G = exp(-2500/6450) = exp(-0.387597) = 0.678686
        pot = {"CT_FLOWER_POT"}
        precise = self.sp.evidence(rep("A", acc=5, concepts=pot), rep("B", 50, acc=5, concepts=pot))
        loose = self.sp.evidence(rep("A", acc=40, concepts=pot), rep("B", 50, acc=40, concepts=pot))
        self.assertAlmostEqual(precise.score, math.exp(-2500 / 150), places=12)
        self.assertLess(precise.score, 1e-7)
        self.assertAlmostEqual(loose.score, 0.678686, places=5)
        self.assertFalse(loose.details["accuracyDefaulted"])

    def testOneAccuracyMissing(self):
        # a_i = 10, a_j missing -> 30 (flagged) ; point site 5 m
        # sigma^2 = 100 + 900 + 25 = 1025 ; sigma = 32.015621 ; d = 0 -> G = 1
        ev = self.sp.evidence(rep("A", acc=10, concepts={"CT_TYRE"}), rep("B", acc=None, concepts={"CT_TYRE"}))
        self.assertAlmostEqual(ev.details["sigmaM"], 32.015621, places=5)
        self.assertEqual(ev.score, 1.0)
        self.assertTrue(ev.details["accuracyDefaulted"])

    def testDOverSigmaForVeto(self):
        # sigma = sqrt(2200) = 46.904158 ; d = 150 m -> d / sigma = 3.198011 (> kappa = 3, veto in (e))
        ev = self.sp.evidence(rep("A"), rep("B", metresNorth=150))
        self.assertAlmostEqual(ev.details["dOverSigma"], 3.198011, places=5)

    def testMissingCoordinateMasksG(self):
        ev = self.sp.evidence(rep("A", lat=None), rep("B"))
        self.assertEqual((ev.mask, ev.score), (0, 0.0))
        self.assertEqual(ev.details["reason"], "coordinate missing")

    def testFixedSigmaAblation(self):
        # adaptive=False: one fixed sigma = sqrt(30^2 + 30^2 + 20^2) for every pair, accuracy ignored
        sp = Spatial(adaptive=False)
        a = sp.evidence(rep("A", acc=5, concepts={"CT_TYRE"}), rep("B", 50, acc=5, concepts={"CT_TYRE"}))
        self.assertAlmostEqual(a.score, 0.566555, places=5)


if __name__ == "__main__":
    unittest.main()

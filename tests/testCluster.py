"""
Unit tests for module (g): engine/geohash.py, engine/cluster.py, engine/pipeline.py.
A fake compare() with hand-set S values is used, so every decision can be checked by hand.
theta_low 0.4, theta_high 0.7, E_min 0.5, phi 0.5, lambda 7 (window 3 * 7 = 21 days) unless stated.
"""
import math, os, sys, unittest
from datetime import datetime, timedelta
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine.cluster import ClusterStore, bcubed  # noqa: E402
from engine.decision import DUPLICATE, NON_DUPLICATE, POSSIBLE  # noqa: E402
from engine.geohash import bbox, encode, neighbours  # noqa: E402
from engine.report import Report  # noqa: E402

M_PER_DEG = 6371000 * math.pi / 180
T0 = datetime(2025, 6, 1, 8, 0)


def rep(rid, metresNorth=0.0, days=0.0):
    return Report(reportId=rid, lat=6.9 + metresNorth / M_PER_DEG, lon=79.9, reportedAt=T0 + timedelta(days=days))


def fakeCompare(table, coverage=None):
    """S from a table keyed by the two ids (any order); missing pair -> 0. E = 1 unless given."""
    coverage = coverage or {}

    def compare(a, b):
        k = frozenset((a.reportId, b.reportId))
        return SimpleNamespace(score=table.get(k, 0.0), coverage=coverage.get(k, 1.0))
    return compare


def P(a, b):
    return frozenset((a, b))


class TestGeohash(unittest.TestCase):
    def testKnownValue(self):
        # standard example: (57.64911, 10.40744) -> u4pruydqqvj
        self.assertEqual(encode(57.64911, 10.40744, 11), "u4pruydqqvj")
        self.assertEqual(encode(57.64911, 10.40744, 7), "u4pruyd")

    def testCellSize(self):
        # precision 7: 18 lon bits, 17 lat bits -> 360 / 2^18 = 180 / 2^17 = 0.001373291 degrees
        latLo, latHi, lonLo, lonHi = bbox("u4pruyd")
        self.assertAlmostEqual(latHi - latLo, 180 / 2 ** 17, places=12)
        self.assertAlmostEqual(lonHi - lonLo, 360 / 2 ** 18, places=12)
        self.assertTrue(latLo <= 57.64911 < latHi and lonLo <= 10.40744 < lonHi)

    def testNineNeighboursAroundTheCell(self):
        cells = neighbours("u4pruyd")
        self.assertEqual(len(cells), 9)
        self.assertIn("u4pruyd", cells)
        latLo, _, lonLo, _ = bbox("u4pruyd")
        d = 180 / 2 ** 17
        offsets = {(round((bbox(c)[0] - latLo) / d), round((bbox(c)[2] - lonLo) / d)) for c in cells}
        self.assertEqual(offsets, {(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)})


class TestBcubed(unittest.TestCase):
    def testHandExample(self):
        # truth {a,b,c}, {d} ; predicted {a,b}, {c,d}
        # a: P 2/2, R 2/3 ; b: P 2/2, R 2/3 ; c: P 1/2, R 1/3 ; d: P 1/2, R 1/1
        # P = (1 + 1 + 0.5 + 0.5) / 4 = 0.75 ; R = (2/3 + 2/3 + 1/3 + 1) / 4 = 0.666667
        # F1 = 2 * 0.75 * 0.666667 / 1.416667 = 0.705882
        p, r, f = bcubed({"a": 1, "b": 1, "c": 2, "d": 2}, {"a": "x", "b": "x", "c": "x", "d": "y"})
        self.assertAlmostEqual(p, 0.75, places=12)
        self.assertAlmostEqual(r, 2 / 3, places=12)
        self.assertAlmostEqual(f, 0.705882, places=6)

    def testPerfect(self):
        self.assertEqual(bcubed({"a": 5, "b": 5, "c": 9}, {"a": "x", "b": "x", "c": "y"}), (1.0, 1.0, 1.0))


class TestClusterStore(unittest.TestCase):
    def store(self, table, **kw):
        args = dict(thetaLow=0.4, thetaHigh=0.7, eMin=0.5, phi=0.5, lam=7.0)
        args.update(kw)
        cov = args.pop("coverage", None)
        return ClusterStore(fakeCompare(table, cov), **args)

    def testFirstReportStartsCluster(self):
        st = self.store({})
        a = st.process(rep("A"))
        self.assertEqual((a.decision, a.clusterId, a.candidates, a.comparisons), (NON_DUPLICATE, 0, 0, 0))

    def testStrongMatchJoins(self):
        # S(B, A) = 0.9 >= 0.7 ; f_K = 1/1 >= 0.5 -> Duplicate, joins cluster 0 ; 1 comparison (cached)
        st = self.store({P("A", "B"): 0.9})
        st.process(rep("A"))
        b = st.process(rep("B", 20, 1))
        self.assertEqual((b.decision, b.clusterId, b.comparisons), (DUPLICATE, 0, 1))
        self.assertEqual(b.linkFraction, 1.0)

    def testReviewBandStartsNewClusterWithoutPhi(self):
        # S = 0.5 in [0.4, 0.7) -> Possible Duplicate ; no PHI decision -> its own cluster
        st = self.store({P("A", "B"): 0.5})
        st.process(rep("A"))
        b = st.process(rep("B", 20, 1))
        self.assertEqual((b.decision, b.candidateId, b.clusterId), (POSSIBLE, 0, 1))

    def testPhiDecisionMerges(self):
        st = self.store({P("A", "B"): 0.5})
        st.process(rep("A"))
        b = st.process(rep("B", 20, 1), resolveDeferred=lambda r, cid: True)
        self.assertEqual((b.decision, b.clusterId), (POSSIBLE, 0))

    def testLowScoreIsNonDuplicate(self):
        st = self.store({P("A", "B"): 0.2})
        st.process(rep("A"))
        self.assertEqual(st.process(rep("B", 20, 1)).decision, NON_DUPLICATE)

    def testLowCoverageDefers(self):
        # S = 0.95 but E = 0.4 < 0.5 -> Possible Duplicate (insufficient evidence)
        st = self.store({P("A", "B"): 0.95}, coverage={P("A", "B"): 0.4})
        st.process(rep("A"))
        b = st.process(rep("B", 20, 1))
        self.assertEqual(b.decision, POSSIBLE)
        self.assertIn("insufficient evidence", b.reason)

    def testMedoidAndAntiChaining(self):
        # cluster {A, B, D}: S(A,B) 0.9, S(A,D) 0.9, S(B,D) 0.5 (B and D joined through A)
        #   sums: A 1.8, B 1.4, D 1.4 -> medoid A
        # new C: S(C,A) 0.9, S(C,B) 0.2, S(C,D) 0.2
        #   S(C, medoid) = 0.9 >= 0.7 but f_K = 1/3 = 0.333 < phi 0.5 -> Possible Duplicate (anti-chaining)
        t = {P("A", "B"): 0.9, P("A", "D"): 0.9, P("B", "D"): 0.5,
             P("C", "A"): 0.9, P("C", "B"): 0.2, P("C", "D"): 0.2}
        st = self.store(t)
        st.process(rep("A"))
        st.process(rep("B", 10, 1))
        st.process(rep("D", 10, 2))
        self.assertEqual(st.clusters[0].medoid.reportId, "A")
        c = st.process(rep("C", 5, 3))
        self.assertEqual(c.decision, POSSIBLE)
        self.assertAlmostEqual(c.linkFraction, 1 / 3, places=12)
        self.assertIn("anti-chaining", c.reason)
        # with phi = 0.3, f_K = 0.333 >= 0.3 -> Duplicate
        st2 = self.store(t, phi=0.3)
        for r in (rep("A"), rep("B", 10, 1), rep("D", 10, 2)):
            st2.process(r)
        self.assertEqual(st2.process(rep("C", 5, 3)).decision, DUPLICATE)

    def testBlockingByPlace(self):
        # B is 1 km north: not in the 3 x 3 cells around A (each cell about 153 m) -> no candidate
        st = self.store({P("A", "B"): 0.99})
        st.process(rep("A"))
        b = st.process(rep("B", 1000, 1))
        self.assertEqual((b.decision, b.candidates, b.comparisons), (NON_DUPLICATE, 0, 0))

    def testBlockingByTime(self):
        # window = 3 * lambda = 21 days: 20 days -> candidate ; 22 days -> not
        st = self.store({P("A", "B"): 0.99, P("A", "C"): 0.99})
        st.process(rep("A"))
        self.assertEqual(st.process(rep("B", 0, 20)).decision, DUPLICATE)
        st = self.store({P("A", "C"): 0.99})
        st.process(rep("A"))
        self.assertEqual(st.process(rep("C", 0, 22)).candidates, 0)

    def testNoBlockingComparesEverything(self):
        # ablation A5: without blocking the far report is compared too (1 comparison)
        st = self.store({}, blocking=False)
        st.process(rep("A"))
        self.assertEqual(st.process(rep("B", 1000, 60)).comparisons, 1)

    def testBestClusterIsHighestScore(self):
        # two clusters (A and B are 40 m apart but S(A,B) = 0.1 -> separate). C: S(C,A) 0.75, S(C,B) 0.95 -> joins B's
        st = self.store({P("A", "B"): 0.1, P("C", "A"): 0.75, P("C", "B"): 0.95})
        st.process(rep("A"))
        st.process(rep("B", 40, 1))
        c = st.process(rep("C", 20, 2))
        self.assertEqual((c.decision, c.clusterId, c.candidates), (DUPLICATE, 1, 2))

    def testBadSettings(self):
        with self.assertRaises(ValueError):
            ClusterStore(fakeCompare({}), thetaLow=0.8, thetaHigh=0.5)


class TestPipeline(unittest.TestCase):
    def testFeatureSwitches(self):
        from engine.ccn import Ccn
        from engine.context import Context
        from engine.fusion import Fusion
        from engine.lexicon import Lexicon
        from engine.pipeline import Gmstef
        from engine.preprocess import makeReport
        from engine.spatial import Spatial
        from engine.temporal import Temporal
        lex = Lexicon([("CT_TYRE", "CT", "en", "tyre")])
        a = makeReport("A", "old tyre", lang="en", lat=6.9, lon=79.9, reportedAt=T0)
        b = makeReport("B", "old tyre", lang="en", lat=6.9, lon=79.9, reportedAt=T0)
        ccn = Ccn(lex).fit([a, b])
        full = Gmstef(ccn, Spatial(), Temporal(), Context(), Fusion())
        r = full.compare(a, b)
        # identical text, place and time: T = G = M = 1, C missing -> E = 0.85, S = 1
        self.assertAlmostEqual(r.score, 1.0, places=9)
        self.assertAlmostEqual(r.coverage, 0.85, places=12)
        noText = Gmstef(ccn, Spatial(), Temporal(), Context(), Fusion(), features=("G", "M", "C"))
        self.assertAlmostEqual(noText.compare(a, b).coverage, 0.50, places=12)   # 0.30 + 0.20
        self.assertNotIn("T", noText.compare(a, b).evidence)
        with self.assertRaises(ValueError):
            Gmstef(ccn, Spatial(), Temporal(), Context(), Fusion(), features=("X",))


if __name__ == "__main__":
    unittest.main()

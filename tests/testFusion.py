"""
Unit tests for engine/fusion.py, module (e). Expected numbers are worked out by hand in the
comments. Base weights w = (T 0.35, G 0.30, M 0.20, C 0.15) unless stated.
"""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine.evidence import Evidence  # noqa: E402
from engine.fusion import Fusion, checkWeights  # noqa: E402


def evidence(T=0.62, G=0.89, M=0.99, C=0.67, masks=(1, 1, 1, 1), dOverSigma=0.5,
             statusReset=False, ctA=("CT_TYRE",), ctB=("CT_TYRE",)):
    mT, mG, mM, mC = masks
    return {"T": Evidence("T", T, mT, {"ctA": list(ctA), "ctB": list(ctB)}),
            "G": Evidence("G", G, mG, {"dOverSigma": dOverSigma}),
            "M": Evidence("M", M, mM, {"statusReset": statusReset}),
            "C": Evidence("C", C, mC, {})}


class TestFusion(unittest.TestCase):
    def setUp(self):
        self.fu = Fusion()

    def testProposalExample(self):
        # Figure 3.10: T 0.62, G 0.89, M 0.99, C 0.67, all available, no gates
        # S = 0.35*0.62 + 0.30*0.89 + 0.20*0.99 + 0.15*0.67
        #   = 0.2170 + 0.2670 + 0.1980 + 0.1005 = 0.7825   (proposal: about 0.78) ; E = 1.00
        r = self.fu.fuse(evidence())
        self.assertAlmostEqual(r.score, 0.7825, places=10)
        self.assertAlmostEqual(r.coverage, 1.0, places=12)
        self.assertEqual(r.triggered, [])
        self.assertAlmostEqual(r.contributions["G"], 0.267, places=10)

    def testRenormaliseWhenCMissing(self):
        # m_C = 0: E = 0.35 + 0.30 + 0.20 = 0.85
        # w' = 0.35/0.85 = 0.411765, 0.30/0.85 = 0.352941, 0.20/0.85 = 0.235294, C 0
        # S = (0.2170 + 0.2670 + 0.1980) / 0.85 = 0.682 / 0.85 = 0.802353
        r = self.fu.fuse(evidence(masks=(1, 1, 1, 0)))
        self.assertAlmostEqual(r.coverage, 0.85, places=12)
        self.assertAlmostEqual(r.weights["T"], 0.411765, places=6)
        self.assertAlmostEqual(r.weights["C"], 0.0, places=12)
        self.assertAlmostEqual(r.score, 0.802353, places=6)
        self.assertEqual(r.missing, ["C"])

    def testRenormalisedWeightsSumToOne(self):
        r = self.fu.fuse(evidence(masks=(1, 0, 1, 0)))
        self.assertAlmostEqual(sum(r.weights.values()), 1.0, places=12)
        # E = 0.35 + 0.20 = 0.55
        self.assertAlmostEqual(r.coverage, 0.55, places=12)

    def testAbsentModuleCountsAsMissing(self):
        # only T and G given: E = 0.65 ; S = (0.35*0.62 + 0.30*0.89) / 0.65 = 0.484 / 0.65 = 0.744615
        ev = evidence()
        r = self.fu.fuse({"T": ev["T"], "G": ev["G"]})
        self.assertAlmostEqual(r.coverage, 0.65, places=12)
        self.assertAlmostEqual(r.score, 0.744615, places=6)

    def testNothingAvailable(self):
        r = self.fu.fuse(evidence(masks=(0, 0, 0, 0)))
        self.assertEqual((r.score, r.coverage), (0.0, 0.0))

    def testSpatialVeto(self):
        # d / sigma = 3.2 > kappa = 3 -> g_space = 0 -> S = 0 however strong the text is
        r = self.fu.fuse(evidence(T=1.0, dOverSigma=3.2))
        self.assertEqual(r.score, 0.0)
        self.assertEqual(r.triggered, ["space"])
        self.assertAlmostEqual(r.base, 0.35 + 0.267 + 0.198 + 0.1005, places=10)

    def testVetoBoundaryIsStrict(self):
        # d = exactly 3 sigma is NOT vetoed (rule is d > kappa * sigma)
        self.assertAlmostEqual(self.fu.fuse(evidence(dOverSigma=3.0)).score, 0.7825, places=10)

    def testNoVetoWhenGMissing(self):
        # G unavailable -> g_space = 1 ; missing evidence shows up in E instead
        r = self.fu.fuse(evidence(masks=(1, 0, 1, 1), dOverSigma=None))
        self.assertEqual(r.gates["space"], 1.0)
        self.assertAlmostEqual(r.coverage, 0.70, places=12)

    def testStatusGate(self):
        r = self.fu.fuse(evidence(M=0.0, statusReset=True))
        self.assertEqual(r.score, 0.0)
        self.assertEqual(r.triggered, ["status"])

    def testConceptConflictPenalty(self):
        # CT_TYRE vs CT_TANK are disjoint -> g_conf = 1 - 0.5 -> S = 0.7825 * 0.5 = 0.39125
        r = self.fu.fuse(evidence(ctA=("CT_TYRE",), ctB=("CT_TANK",)))
        self.assertAlmostEqual(r.score, 0.39125, places=10)
        self.assertEqual(r.triggered, ["conflict"])

    def testNoConflictWhenOverlapOrOneSideEmpty(self):
        self.assertAlmostEqual(self.fu.fuse(evidence(ctA=("CT_TYRE", "CT_TANK"), ctB=("CT_TANK",))).score, 0.7825, places=10)
        self.assertAlmostEqual(self.fu.fuse(evidence(ctA=(), ctB=("CT_TANK",))).score, 0.7825, places=10)

    def testOtherRho(self):
        # rho = 0.75 -> g_conf = 0.25 -> S = 0.7825 * 0.25 = 0.195625
        r = Fusion(rho=0.75).fuse(evidence(ctB=("CT_TANK",)))
        self.assertAlmostEqual(r.score, 0.195625, places=10)

    def testGatesOff(self):
        # ablation: no gates -> veto and conflict do nothing -> S = 0.7825
        r = Fusion(gates=()).fuse(evidence(dOverSigma=9.0, ctB=("CT_TANK",)))
        self.assertAlmostEqual(r.score, 0.7825, places=10)

    def testNoRenormaliseIsLinearSum(self):
        # renormalise=False, C missing: S = 0.217 + 0.267 + 0.198 + 0 = 0.682 (B4-style)
        r = Fusion(gates=(), renormalise=False).fuse(evidence(masks=(1, 1, 1, 0)))
        self.assertAlmostEqual(r.score, 0.682, places=10)
        self.assertAlmostEqual(r.coverage, 0.85, places=12)

    def testOtherWeights(self):
        # w = (0.5, 0.5, 0, 0): S = 0.5*0.62 + 0.5*0.89 = 0.755
        r = Fusion(weights={"T": 0.5, "G": 0.5, "M": 0.0, "C": 0.0}).fuse(evidence())
        self.assertAlmostEqual(r.score, 0.755, places=10)

    def testBadSettings(self):
        with self.assertRaises(ValueError):
            checkWeights({"T": 0.5, "G": 0.5, "M": 0.5, "C": 0.0})   # sum 1.5
        with self.assertRaises(ValueError):
            checkWeights({"T": 1.2, "G": -0.2, "M": 0.0, "C": 0.0})  # negative
        with self.assertRaises(ValueError):
            Fusion(gates=("magic",))
        with self.assertRaises(ValueError):
            Fusion(kappa=0)


if __name__ == "__main__":
    unittest.main()

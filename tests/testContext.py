"""Unit tests for engine/context.py, module (d). Expected values worked out by hand in comments."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine.context import Context, norm  # noqa: E402
from engine.report import Report  # noqa: E402


def rep(rid, **structured):
    return Report(reportId=rid, structured=structured)


class TestContext(unittest.TestCase):
    def setUp(self):
        self.ctx = Context()

    def testProposalExample(self):
        # Figure 3.10: container type and place type match, GN division differs -> C = 2/3 = 0.666667
        a = rep("A", category="tyres", siteType="school", area="Dehiwala East")
        b = rep("B", category="tyres", siteType="school", area="Dehiwala West")
        ev = self.ctx.evidence(a, b)
        self.assertAlmostEqual(ev.score, 2 / 3, places=12)
        self.assertEqual(ev.mask, 1)
        self.assertEqual(ev.details["differ"], ["area"])

    def testOnlySharedFieldsCount(self):
        # B has no area -> F = {category, siteType} ; category matches, siteType differs -> C = 1/2
        a = rep("A", category="tyres", siteType="school", area="Dehiwala East")
        b = rep("B", category="tyres", siteType="temple")
        ev = self.ctx.evidence(a, b)
        self.assertAlmostEqual(ev.score, 0.5, places=12)
        self.assertEqual(ev.details["compared"], ["category", "siteType"])

    def testAllMatchAndNoneMatch(self):
        self.assertEqual(self.ctx.evidence(rep("A", category="drain"), rep("B", category="drain")).score, 1.0)
        ev = self.ctx.evidence(rep("A", category="drain"), rep("B", category="tank"))
        self.assertEqual((ev.score, ev.mask), (0.0, 1))   # evidence exists and says "different"

    def testNoSharedFieldMasksC(self):
        ev = self.ctx.evidence(rep("A", category="drain"), rep("B", area="Kotte"))
        self.assertEqual((ev.score, ev.mask), (0.0, 0))
        ev = self.ctx.evidence(rep("A"), rep("B"))
        self.assertEqual((ev.score, ev.mask), (0.0, 0))

    def testEmptyAndNanAreMissing(self):
        # "" and NaN are not values -> only category is compared -> C = 1/1
        a = rep("A", category="Tyres", siteType="", area=float("nan"))
        b = rep("B", category="tyres ", siteType="school", area="Kotte")
        ev = self.ctx.evidence(a, b)
        self.assertEqual((ev.score, ev.details["compared"]), (1.0, ["category"]))

    def testNormalise(self):
        self.assertEqual(norm("  Tyres "), "tyres")
        self.assertIsNone(norm("   "))
        self.assertIsNone(norm(None))

    def testCustomFields(self):
        # only area is used -> areas differ -> C = 0, m_C = 1
        ev = Context(fields=("area",)).evidence(rep("A", category="x", area="Kotte"),
                                                rep("B", category="x", area="Borella"))
        self.assertEqual((ev.score, ev.mask), (0.0, 1))
        with self.assertRaises(ValueError):
            Context(fields=())


if __name__ == "__main__":
    unittest.main()

"""
Unit tests for engine/ccn.py, module (a). Every expected number is worked out by hand in the
comment above it (ln = natural log).
"""
import math, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine.ccn import Ccn, ConceptIdf, NgramTfidf, charNgrams, smoothIdf, tConcept  # noqa: E402
from engine.evidence import Evidence  # noqa: E402
from engine.lexicon import Lexicon  # noqa: E402
from engine.preprocess import makeReport  # noqa: E402

TINY = Lexicon([
    ("CT_TYRE", "CT", "en", "tyre"), ("CT_TYRE", "CT", "si", "ටයර්"), ("CT_TYRE", "CT", "ta", "டயர்"),
    ("LM_SCHOOL", "LM", "en", "school"), ("LM_SCHOOL", "LM", "si", "පාසල"),
    ("WC_RAIN", "WC", "en", "rain"), ("WC_RAIN", "WC", "si", "වැසි"),
], version="tiny")


class TestIdf(unittest.TestCase):
    def testSmoothIdf(self):
        # N = 4, df = 3: ln(5/4) + 1 = 0.223144 + 1 = 1.223144
        self.assertAlmostEqual(smoothIdf(4, 3), 1.223144, places=6)

    def testConceptIdfFit(self):
        # sets {X,Y}, {Y}, {Y,Z}, {} -> N = 4, df: X=1, Y=3, Z=1
        idf = ConceptIdf().fit([{"X", "Y"}, {"Y"}, {"Y", "Z"}, set()])
        self.assertAlmostEqual(idf("X"), math.log(5 / 2) + 1, places=9)   # 1.916291
        self.assertAlmostEqual(idf("Y"), 1.223144, places=6)               # ln(5/4) + 1
        self.assertAlmostEqual(idf("Z"), 1.916291, places=6)
        self.assertAlmostEqual(idf("NEW"), 2.609438, places=6)             # never seen: ln(5) + 1

    def testCommonConceptCountsLess(self):
        idf = ConceptIdf().fit([{"WC_STAGNANT"}, {"WC_STAGNANT"}, {"WC_STAGNANT", "LM_SCHOOL"}])
        self.assertLess(idf("WC_STAGNANT"), idf("LM_SCHOOL"))


class TestTConcept(unittest.TestCase):
    def testHandExample(self):
        # idf X=1, Y=2, Z=3 ; A = {X,Y}, B = {Y,Z}
        # intersection {Y} = 2 ; union {X,Y,Z} = 1+2+3 = 6 ; T = 2/6 = 0.333333
        idf = {"X": 1.0, "Y": 2.0, "Z": 3.0}.get
        self.assertAlmostEqual(tConcept({"X", "Y"}, {"Y", "Z"}, idf), 1 / 3, places=9)

    def testWithFittedIdf(self):
        # idf from testConceptIdfFit: X=1.916291, Y=1.223144, Z=1.916291
        # T = 1.223144 / (1.916291 + 1.223144 + 1.916291) = 1.223144 / 5.055726 = 0.241932
        idf = ConceptIdf().fit([{"X", "Y"}, {"Y"}, {"Y", "Z"}, set()])
        self.assertAlmostEqual(tConcept({"X", "Y"}, {"Y", "Z"}, idf), 0.241932, places=5)

    def testEdgeCases(self):
        idf = {"X": 1.0, "Y": 2.0}.get
        self.assertEqual(tConcept(set(), set(), idf), 0.0)          # empty union -> 0, no division by 0
        self.assertEqual(tConcept({"X"}, set(), idf), 0.0)          # nothing shared
        self.assertEqual(tConcept({"X", "Y"}, {"Y", "X"}, idf), 1.0)  # identical sets


class TestNgram(unittest.TestCase):
    def testCharNgramsInsideWordBoundaries(self):
        # " ab " with n = 3..5 -> " ab", "ab " (n=3) and " ab " (n=4); no 5-gram
        self.assertEqual(charNgrams("ab", 3, 5), {" ab": 1, "ab ": 1, " ab ": 1})

    def testCosineHandExample(self):
        # fit on "ab", "ac" with 3-grams: 4 grams, each df = 1, N = 2
        #   seen idf w = ln(3/2) + 1 = 1.405465 ; unseen idf u = ln(3) + 1 = 2.098612
        # "ab"    -> grams " ab", "ab "          weights (w, w)
        # "ab zz" -> grams " ab", "ab ", " zz", "zz "  weights (w, w, u, u)   (" zz" is unseen)
        # cosine = 2w^2 / (sqrt(2w^2) * sqrt(2w^2 + 2u^2)) = w / sqrt(w^2 + u^2)
        #        = 1.405465 / sqrt(1.975332 + 4.404172) = 1.405465 / 2.525768 = 0.556450
        m = NgramTfidf(3, 3).fit(["ab", "ac"])
        self.assertAlmostEqual(m.cosine("ab", "ab zz"), 0.556450, places=5)

    def testIdenticalAndDisjoint(self):
        m = NgramTfidf(3, 5).fit(["old tyres", "blocked drain"])
        self.assertAlmostEqual(m.cosine("old tyres", "old tyres"), 1.0, places=9)
        self.assertEqual(m.cosine("old tyres", "xyz"), 0.0)
        self.assertEqual(m.cosine("", "old tyres"), 0.0)             # empty text has no vector

    def testSublinearTf(self):
        # "ab ab" has every gram twice: all weights scale by (1 + ln 2), so the cosine stays 1
        m = NgramTfidf(3, 3).fit(["ab", "ac"])
        self.assertAlmostEqual(m.cosine("ab", "ab ab"), 1.0, places=9)


def rep(rid, text, lang):
    return makeReport(rid, text, lang=lang)


class TestCcnEvidence(unittest.TestCase):
    def setUp(self):
        # development reports -> concept sets {TYRE,RAIN}, {TYRE,RAIN}, {TYRE}, {SCHOOL}
        # N = 4 ; df TYRE=3, RAIN=2, SCHOOL=1
        #   idf TYRE   = ln(5/4) + 1 = 1.223144
        #   idf RAIN   = ln(5/3) + 1 = 1.510826
        #   idf SCHOOL = ln(5/2) + 1 = 1.916291
        dev = [rep("D1", "tyre rain", "en"), rep("D2", "ටයර් වැසි", "si"),
               rep("D3", "old tyre", "en"), rep("D4", "පාසල", "si")]
        self.ccn = Ccn(TINY).fit(dev)

    def testIdfValues(self):
        self.assertAlmostEqual(self.ccn.idf("CT_TYRE"), 1.223144, places=6)
        self.assertAlmostEqual(self.ccn.idf("WC_RAIN"), 1.510826, places=6)
        self.assertAlmostEqual(self.ccn.idf("LM_SCHOOL"), 1.916291, places=6)

    def testCrossLanguagePairUsesConceptsOnly(self):
        # A (en) = {TYRE, SCHOOL} ; B (si) = {TYRE, RAIN}
        # T_concept = idf(TYRE) / (idf(TYRE) + idf(SCHOOL) + idf(RAIN))
        #           = 1.223144 / (1.223144 + 1.916291 + 1.510826) = 1.223144 / 4.650261 = 0.263027
        # languages differ -> T_ngram = 0 -> T = 0.263027, m_T = 1
        ev = self.ccn.evidence(rep("A", "old tyres near the school", "en"), rep("B", "ටයර්වල වැසි වතුර", "si"))
        self.assertEqual(ev.mask, 1)
        self.assertAlmostEqual(ev.score, 0.263027, places=5)
        self.assertEqual(ev.details["tNgram"], 0.0)
        self.assertEqual(ev.details["shared"], ["CT_TYRE"])
        self.assertEqual(ev.details["ctA"], ["CT_TYRE"])

    def testCrossLanguageSameMeaningIsOne(self):
        # {TYRE, RAIN} vs {TYRE, RAIN} -> T_concept = 1 although the texts share no characters
        ev = self.ccn.evidence(rep("A", "tyres full of rain water", "en"), rep("B", "ටයර්වල වැසි වතුර", "si"))
        self.assertAlmostEqual(ev.score, 1.0, places=9)

    def testCrossLanguageEmptyConceptSetMasksT(self):
        ev = self.ccn.evidence(rep("A", "please come quickly", "en"), rep("B", "ටයර්", "si"))
        self.assertEqual((ev.mask, ev.score), (0, 0.0))

    def testSameLanguageNoConceptsUsesNgram(self):
        # no concepts on either side: T_concept = 0, but same language so T_ngram is used
        ev = self.ccn.evidence(rep("A", "please come quickly", "en"), rep("B", "please come quickly", "en"))
        self.assertEqual(ev.mask, 1)
        self.assertAlmostEqual(ev.score, 1.0, places=9)

    def testSameLanguageTakesMax(self):
        a, b = rep("A", "old tyre near school", "en"), rep("B", "old tyres with rain", "en")
        ev = self.ccn.evidence(a, b)
        self.assertAlmostEqual(ev.score, max(ev.details["tConcept"], ev.details["tNgram"]), places=12)
        self.assertGreater(ev.details["tNgram"], 0.0)

    def testMissingDescriptionMasksT(self):
        ev = self.ccn.evidence(rep("A", "", "en"), rep("B", "old tyre", "en"))
        self.assertEqual((ev.mask, ev.score), (0, 0.0))
        self.assertEqual(ev.details["reason"], "description missing")

    def testNgramSwitchOff(self):
        # ablation switch: T = T_concept only
        ccn = Ccn(TINY, useNgram=False).fit([rep("D1", "tyre", "en")])
        ev = ccn.evidence(rep("A", "please come", "en"), rep("B", "please come", "en"))
        self.assertEqual(ev.score, 0.0)

    def testNotFittedRaises(self):
        with self.assertRaises(RuntimeError):
            Ccn(TINY).evidence(rep("A", "tyre", "en"), rep("B", "tyre", "en"))


class TestEvidence(unittest.TestCase):
    def testMaskZeroForcesScoreZero(self):
        self.assertEqual(Evidence("T", 0.7, 0).score, 0.0)

    def testOutOfRange(self):
        with self.assertRaises(ValueError):
            Evidence("T", 1.5, 1)
        with self.assertRaises(ValueError):
            Evidence("T", 0.5, 2)


if __name__ == "__main__":
    unittest.main()

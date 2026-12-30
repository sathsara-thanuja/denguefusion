"""Unit tests for engine/lexicon.py (BSCL matching). Uses the real lexicon/bsclV1.csv."""
import os, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from engine.lexicon import Lexicon, GROUPS, stripSuffix  # noqa: E402
from engine.preprocess import cleanText  # noqa: E402

LEX = Lexicon.load(os.path.join(ROOT, "lexicon", "bsclV1.csv"))


def concepts(text):
    return LEX.concepts(cleanText(text))


class TestLexiconFile(unittest.TestCase):
    def testAllGroupsPresent(self):
        self.assertEqual(set(LEX.groupOf.values()), set(GROUPS))

    def testVersionFromFileName(self):
        self.assertEqual(LEX.version, "bsclV1")

    def testSameFormTwoConceptsIsAnError(self):
        with self.assertRaises(ValueError):
            Lexicon([("CT_TYRE", "CT", "en", "tyre"), ("CT_TANK", "CT", "en", "tyre")])

    def testConceptMustMatchGroup(self):
        with self.assertRaises(ValueError):
            Lexicon([("CT_TYRE", "WC", "en", "tyre")])


class TestSuffixAndPrefix(unittest.TestCase):
    def testEnglishPlural(self):
        self.assertIn("tyre", stripSuffix("tyres"))
        self.assertIn("mosquito", stripSuffix("mosquitoes"))

    def testSinhalaSuffix(self):
        self.assertEqual(LEX.lookupToken("පාසලේ"), ("LM_SCHOOL", "suffix"))   # පාසල + ේ
        self.assertEqual(LEX.lookupToken("ටයර්වල"), ("CT_TYRE", "suffix"))    # ටයර් + වල

    def testTamilViramaDrops(self):
        # கோவில் + உக்கு -> கோவிலுக்கு : the pulli (்) on ல் disappears
        self.assertEqual(LEX.lookupToken("கோவிலுக்கு")[0], "LM_TEMPLE")
        self.assertEqual(LEX.lookupToken("பள்ளிவாசலுக்கு")[0], "LM_MOSQUE")

    def testLongestPrefix(self):
        self.assertEqual(LEX.lookupToken("நீர்த்தொட்டியில்"), ("CT_TANK", "prefix"))
        self.assertEqual(LEX.lookupToken("මදුරුවෝ"), ("WC_MOSQUITO", "prefix"))

    def testNoPrefixLookupForEnglish(self):
        self.assertEqual(LEX.lookupToken("wellawatte"), (None, None))
        self.assertEqual(LEX.lookupToken("well")[0], "CT_WELL")

    def testCanIsNotACan(self):
        self.assertNotIn("CT_DISCARDED_CONTAINER", concepts("you can see water"))
        self.assertIn("CT_DISCARDED_CONTAINER", concepts("plastic bottles and cans"))


class TestExtraction(unittest.TestCase):
    def testSameConceptsInThreeLanguages(self):
        en = concepts("Old tyres piled up and filled with rain water, mosquito larvae seen")
        si = concepts("පැරණි ටයර් ගොඩක වැසි වතුර පිරිලා මදුරු කීටයන් ඉන්නවා")
        ta = concepts("பழைய டயர்களில் மழைநீர் தேங்கி கொசு புழுக்கள் உள்ளன")
        for c in ("CT_TYRE", "WC_RAIN", "WC_MOSQUITO", "WC_LARVAE"):
            self.assertIn(c, en)
            self.assertIn(c, si)
            self.assertIn(c, ta)

    def testLongestPhraseWins(self):
        self.assertEqual(concepts("මුස්ලිම් පල්ලිය අසල"), {"LM_MOSQUE", "POS_NEAR"})
        self.assertEqual(concepts("කතෝලික පල්ලිය පිටුපස"), {"LM_CHURCH", "POS_BEHIND"})

    def testRoofVersusCovered(self):
        # වහලේ = on the roof ; වහලා නැහැ = not covered
        self.assertEqual(concepts("වහලේ වතුර ටැංකිය වහලා නැහැ"), {"POS_ROOF", "CT_TANK", "WC_UNCOVERED"})

    def testMarketIsNotCoconut(self):
        self.assertEqual(concepts("පොළ අසල"), {"LM_MARKET", "POS_NEAR"})
        self.assertEqual(concepts("පොල් කටු"), {"CT_COCONUT_SHELL"})

    def testGutterIsNotDrain(self):
        self.assertEqual(concepts("வடிகுழாய்"), {"CT_GUTTER"})
        self.assertEqual(concepts("வடிகால்"), {"CT_DRAIN"})

    def testZeroWidthJoinerForm(self):
        self.assertIn("LM_PLAYGROUND", concepts("ක්\u200dරීඩාංගණය අසල"))

    def testEmptyText(self):
        self.assertEqual(concepts(""), frozenset())
        self.assertEqual(concepts("hello there"), frozenset())

    def testCoverageCountsContentTokens(self):
        # content tokens: old, tyres, water ("the" is a stop word); mapped: tyres -> 1 of 3
        mapped, content, unmapped = LEX.coverage(cleanText("old tyres the water"))
        self.assertEqual((mapped, content), (1, 3))
        self.assertEqual(unmapped, ["old", "water"])


if __name__ == "__main__":
    unittest.main()

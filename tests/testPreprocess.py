"""Unit tests for engine/preprocess.py. Run: python -m unittest discover -s tests -p "test*.py" -v"""
import os, sys, unicodedata, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine.preprocess import cleanText, detectLanguage, makeReport  # noqa: E402


class TestCleanText(unittest.TestCase):
    def testLowerAndPunctuation(self):
        self.assertEqual(cleanText("Old TYRES, near the school!! 2 weeks"), "old tyres near the school weeks")

    def testNfcSameAsComposed(self):
        composed = "කෝට්ටේ"
        decomposed = unicodedata.normalize("NFD", composed)
        self.assertEqual(cleanText(decomposed), cleanText(composed))

    def testZeroWidthJoinerRemoved(self):
        self.assertEqual(cleanText("ක්\u200dරීඩාංගණය"), "ක්රීඩාංගණය")

    def testVowelSignsKept(self):
        # the vowel signs are Unicode marks; they must not be turned into spaces
        self.assertEqual(cleanText("பாடசாலைக்கு"), "பாடசாலைக்கு")

    def testMissing(self):
        self.assertEqual(cleanText(None), "")
        self.assertEqual(cleanText(float("nan")), "")
        self.assertEqual(cleanText("  ...  "), "")


class TestDetectLanguage(unittest.TestCase):
    def testScripts(self):
        self.assertEqual(detectLanguage("පාසල පිටුපස වතුර"), "si")
        self.assertEqual(detectLanguage("பாடசாலைக்கு பின்னால் தண்ணீர்"), "ta")
        self.assertEqual(detectLanguage("Water behind the school"), "en")

    def testRomanised(self):
        self.assertEqual(detectLanguage("pansala langa wathura pirila"), "rom")

    def testOneSinglishWordIsStillEnglish(self):
        self.assertEqual(detectLanguage("water near the pansala"), "en")

    def testEmpty(self):
        self.assertEqual(detectLanguage("1234 !!"), "")


class TestMakeReport(unittest.TestCase):
    def testMissingFieldsFlaggedNotFilled(self):
        r = makeReport("R1", "Old tyres", lang="en", lat=6.9, lon=None)
        self.assertIsNone(r.lon)
        self.assertIn("lon", r.missing)
        self.assertIn("accuracyM", r.missing)
        self.assertNotIn("lat", r.missing)

    def testLanguageDetectedWhenNotGiven(self):
        self.assertEqual(makeReport("R1", "டயர்களில் மழைநீர்").lang, "ta")

    def testGivenLanguageKept(self):
        self.assertEqual(makeReport("R1", "Old tyres", lang="en").lang, "en")

    def testEmptyDescription(self):
        r = makeReport("R1", "", lang="si")
        self.assertEqual(r.text, "")
        self.assertEqual(r.lang, "")
        self.assertIn("description", r.missing)


if __name__ == "__main__":
    unittest.main()

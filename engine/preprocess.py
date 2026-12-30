"""
Pre-processing (Section 3.4.3). Text: Unicode NFC, zero-width characters removed, lower-case,
punctuation and digits replaced by spaces, whitespace collapsed. Language tag by Unicode script
range plus a small romanised-Sinhala word list. Missing fields are flagged, never imputed.
"""
import math
import unicodedata

from engine.report import Report

ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\ufeff"), None)
SINHALA = (0x0D80, 0x0DFF)
TAMIL = (0x0B80, 0x0BFF)

# Common romanised Sinhala (Singlish) words. If a Latin-script text has at least
# ROMANISED_MIN of them it is tagged "rom" instead of "en".
ROMANISED_WORDS = frozenset("""
wathura watura thiyenawa tiyenawa thiyanawa pirila radila radilaa maduru maduruwo keetayan
kitayan langa laga pitipasse pitupasa pansala paasala iskole kanuwa kanuwe tayar wahi wahila
godak godakma ehema mehema neha naha nehe karanna karanawa inna innawa handiya pola pol linda
lindak kunu ela wala walin eke ekak api oya mama
""".split())
ROMANISED_MIN = 2


def cleanText(text):
    """NFC, no zero-width chars, lower-case, keep letters and combining marks only."""
    if text is None or (isinstance(text, float) and math.isnan(text)):
        return ""
    t = unicodedata.normalize("NFC", str(text)).translate(ZERO_WIDTH).lower()
    # Sinhala/Tamil vowel signs are Unicode "marks" (category M*), so they must be kept
    t = "".join(ch if (ch.isalpha() or unicodedata.category(ch).startswith("M")) else " " for ch in t)
    return " ".join(t.split())


def scriptOf(ch):
    o = ord(ch)
    if SINHALA[0] <= o <= SINHALA[1]:
        return "si"
    if TAMIL[0] <= o <= TAMIL[1]:
        return "ta"
    if ch.isascii() and ch.isalpha():
        return "latin"
    return None


def detectLanguage(text):
    """Majority script of the letters. Latin text is 'rom' if it has enough Singlish words."""
    t = cleanText(text)
    counts = {"si": 0, "ta": 0, "latin": 0}
    for ch in t:
        s = scriptOf(ch)
        if s:
            counts[s] += 1
    if not any(counts.values()):
        return ""
    best = max(counts, key=counts.get)
    if best != "latin":
        return best
    hits = sum(1 for w in t.split() if w in ROMANISED_WORDS)
    return "rom" if hits >= ROMANISED_MIN else "en"


def _isMissing(v):
    return v is None or (isinstance(v, float) and math.isnan(v)) or (isinstance(v, str) and not v.strip())


def makeReport(reportId, description, lang=None, lat=None, lon=None, accuracyM=None,
               reportedAt=None, status=None, closedAt=None, structured=None):
    """Build a Report. lang: use the given tag if present, else detect it from the text."""
    missing = [name for name, v in (("description", description), ("lat", lat), ("lon", lon),
                                    ("accuracyM", accuracyM), ("reportedAt", reportedAt))
               if _isMissing(v)]
    text = cleanText(description)
    tag = lang if not _isMissing(lang) else detectLanguage(description)
    return Report(reportId=str(reportId), text=text,
                  rawText="" if _isMissing(description) else str(description),
                  lang=tag if text else "",
                  lat=None if _isMissing(lat) else float(lat),
                  lon=None if _isMissing(lon) else float(lon),
                  accuracyM=None if _isMissing(accuracyM) else float(accuracyM),
                  reportedAt=None if _isMissing(reportedAt) else reportedAt,
                  status=status, closedAt=closedAt, structured=dict(structured or {}),
                  missing=missing)

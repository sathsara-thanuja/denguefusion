"""
Breeding-Site Concept Lexicon (BSCL, Section 3.4.4) and concept extraction for CCN (a).

Lexicon file (CSV, UTF-8): conceptId, group, lang, form
  group is CT (container type), LM (landmark), POS (relative position) or WC (water condition).
  form may be one word or a phrase ("flower pot", "කතෝලික පල්ලිය"). Forms are cleaned with
  preprocess.cleanText, so they match the cleaned report text.

Matching, left to right over the tokens of a cleaned text:
  1. Phrases first, longest phrase first (so "මුස්ලිම් පල්ලිය" -> LM_MOSQUE wins over shorter forms).
  2. Single tokens: exact form -> light suffix stripping -> longest-prefix lookup.
     Suffix stripping: Sinhala and Tamil case/plural endings (lists below); English plural/-ed/-ing.
     Longest-prefix lookup (Sinhala and Tamil only, because they are agglutinative): the longest
     lexicon form that is a prefix of the token, at least MIN_PREFIX_CHARS code points long and at
     least MIN_PREFIX_RATIO of the token. A final virama (Tamil ், Sinhala ්) on the form may drop,
     because it disappears before a vowel suffix (கோவில் -> கோவிலுக்கு).
  English and romanised tokens use exact + suffix stripping only (no prefix lookup), so "well"
  does not match "wellawatte".
"""
import csv

from engine.preprocess import cleanText, scriptOf

GROUPS = ("CT", "LM", "POS", "WC")
VIRAMA = ("\u0dca", "\u0bcd")  # Sinhala al-lakuna, Tamil pulli
MIN_PREFIX_CHARS = 3
MIN_PREFIX_RATIO = 1 / 3

# Light suffix lists, longest first. They only need to reach a form that is in the lexicon or
# is a prefix of it; the prefix lookup catches the rest.
SINHALA_SUFFIXES = sorted(["වලින්", "වලට", "වල", "යේ", "ේදී", "ෙන්", "කට", "ක්", "ට", "ේ", "ය", "ක", "යි"],
                          key=len, reverse=True)
TAMIL_SUFFIXES = sorted(["த்திற்கு", "த்தில்", "களில்", "களை", "க்கு", "ுக்கு", "கள்", "ில்", "ின்",
                         "ிலிருந்து", "ால்", "ை", "ும்"], key=len, reverse=True)

STOPWORDS = frozenset("""
the a an and or of in on at to for with is are was were be been it its this that there here from by
as has have had very many some please near
සහ හා ඇති මේ ඒ මෙහි එහි නිසා තියෙනවා ඉන්නවා ගොඩක් ගොඩක ලෙස සඳහා
மற்றும் உள்ளது உள்ளன இந்த அந்த ஒரு மிக நிறைய
""".split())


def scriptOfToken(token):
    for ch in token:
        s = scriptOf(ch)
        if s:
            return s
    return None


def latinStems(w):
    out = []
    if w.endswith("ies"):
        out.append(w[:-3] + "y")
    if w.endswith("es"):
        out.append(w[:-2])
    if w.endswith("s") and not w.endswith("ss"):
        out.append(w[:-1])
    if w.endswith("ed"):
        out += [w[:-2], w[:-1]]
    if w.endswith("ing"):
        out += [w[:-3], w[:-3] + "e"]
    return [s for s in out if len(s) >= 3]


def stripSuffix(token):
    """Candidate stems of one token, in the order they are tried."""
    script = scriptOfToken(token)
    if script == "latin":
        return latinStems(token)
    suffixes = SINHALA_SUFFIXES if script == "si" else TAMIL_SUFFIXES if script == "ta" else []
    virama = VIRAMA[0] if script == "si" else VIRAMA[1]
    out = []
    for suf in suffixes:
        if token.endswith(suf) and len(token) - len(suf) >= 2:
            stem = token[:-len(suf)]
            out += [stem, stem + virama]
    return out


def prefixMatches(token, form):
    """True if form is an allowed prefix of token (Sinhala/Tamil only)."""
    if scriptOfToken(token) not in ("si", "ta"):
        return False
    core = form[:-1] if form.endswith(VIRAMA) else form
    for f in (form, core):
        if (len(f) >= MIN_PREFIX_CHARS and len(f) / len(token) >= MIN_PREFIX_RATIO
                and token.startswith(f)):
            return True
    return False


def tokenMatches(token, form):
    return token == form or form in stripSuffix(token) or prefixMatches(token, form)


class Lexicon:
    def __init__(self, rows, version="unversioned"):
        """rows: iterable of (conceptId, group, lang, form)."""
        self.version = version
        self.single, self.phrases, self.groupOf = {}, [], {}
        for conceptId, group, lang, form in rows:
            if group not in GROUPS:
                raise ValueError(f"unknown group {group!r} for {conceptId}")
            if not conceptId.startswith(group + "_"):
                raise ValueError(f"{conceptId} should start with {group}_")
            prev = self.groupOf.setdefault(conceptId, group)
            if prev != group:
                raise ValueError(f"{conceptId} is in two groups")
            toks = tuple(cleanText(form).split())
            if not toks:
                continue
            if len(toks) == 1:
                old = self.single.get(toks[0])
                if old and old != conceptId:
                    raise ValueError(f"form {toks[0]!r} maps to {old} and {conceptId}")
                self.single[toks[0]] = conceptId
            else:
                self.phrases.append((toks, conceptId))
        self.phrases.sort(key=lambda p: len(p[0]), reverse=True)

    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8-sig", newline="") as f:
            rows = [(r["conceptId"].strip(), r["group"].strip(), r["lang"].strip(), r["form"])
                    for r in csv.DictReader(f)]
        import os
        return cls(rows, version=os.path.splitext(os.path.basename(path))[0])

    def lookupToken(self, token):
        """(conceptId, how) for one token, or (None, None)."""
        if token in self.single:
            return self.single[token], "exact"
        for stem in stripSuffix(token):
            if stem in self.single:
                return self.single[stem], "suffix"
        if scriptOfToken(token) in ("si", "ta"):
            virama = VIRAMA[0] if scriptOfToken(token) == "si" else VIRAMA[1]
            for n in range(len(token), MIN_PREFIX_CHARS - 1, -1):
                if n / len(token) < MIN_PREFIX_RATIO:
                    break
                p = token[:n]
                for cand in (p, p + virama):
                    if cand in self.single:
                        return self.single[cand], "prefix"
        return None, None

    def extract(self, text):
        """List of matches: dict(tokens, conceptId, how). text should already be cleaned."""
        toks = text.split()
        out, i = [], 0
        while i < len(toks):
            hit = None
            for ptoks, conceptId in self.phrases:
                n = len(ptoks)
                if i + n <= len(toks) and all(tokenMatches(t, f) for t, f in zip(toks[i:i + n], ptoks)):
                    hit = (n, conceptId, "phrase")
                    break
            if hit is None:
                conceptId, how = self.lookupToken(toks[i])
                if conceptId:
                    hit = (1, conceptId, how)
            if hit:
                n, conceptId, how = hit
                out.append({"tokens": " ".join(toks[i:i + n]), "conceptId": conceptId, "how": how})
                i += n
            else:
                i += 1
        return out

    def concepts(self, text):
        return frozenset(m["conceptId"] for m in self.extract(text))

    def coverage(self, text):
        """(mapped content tokens, all content tokens, unmapped tokens) for one cleaned text."""
        mapped = set()
        for m in self.extract(text):
            mapped.update(m["tokens"].split())
        content = [t for t in text.split() if len(t) >= 2 and t not in STOPWORDS]
        unmapped = [t for t in content if t not in mapped]
        return len(content) - len(unmapped), len(content), unmapped

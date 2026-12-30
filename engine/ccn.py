"""
(a) Cross-lingual Concept Normalisation: text similarity T and availability mask m_T.

  A_i               = concept set of report i (lexicon.Lexicon.concepts)
  idf(c)            = ln((1 + N) / (1 + df(c))) + 1      N = development reports, df = reports with c
                      (smoothed, always > 0; a concept never seen in development gets ln(1 + N) + 1)
  T_concept(i, j)   = sum_{c in A_i & A_j} idf(c) / sum_{c in A_i | A_j} idf(c)   (0 if the union is empty)
  T_ngram(i, j)     = cosine of character 3-5-gram TF-IDF vectors, only if lang_i == lang_j, else 0
                      (n-grams inside word boundaries, sublinear tf 1 + ln(tf), smoothed idf as above)
  T                 = max(T_concept, T_ngram)
  m_T = 0 if either description is missing, or if the languages differ and either concept set is empty.
Both IDFs are fitted on the development (train) split only.

textMode="tfidf" (ablation A1, P without CCN): T = T_ngram for EVERY pair, also across languages,
and m_T = 0 only if a description is missing. Concepts are still extracted, because the site class
of (b) and the conflict gate of (e) use them; only the text score T changes.
"""
import math
from collections import Counter

from engine.evidence import Evidence


def smoothIdf(n, df):
    return math.log((1 + n) / (1 + df)) + 1


class ConceptIdf:
    def fit(self, conceptSets):
        sets = list(conceptSets)
        self.n = len(sets)
        df = Counter()
        for s in sets:
            df.update(set(s))
        self.idfOf = {c: smoothIdf(self.n, k) for c, k in df.items()}
        self.unseen = smoothIdf(self.n, 0)
        return self

    def __call__(self, c):
        return self.idfOf.get(c, self.unseen)


def tConcept(a, b, idf):
    union = set(a) | set(b)
    if not union:
        return 0.0
    return sum(idf(c) for c in set(a) & set(b)) / sum(idf(c) for c in union)


def charNgrams(text, lo, hi):
    """Character n-grams inside word boundaries (like sklearn's char_wb). text is cleaned."""
    out = Counter()
    for w in text.split():
        w = f" {w} "
        for n in range(lo, hi + 1):
            for i in range(len(w) - n + 1):
                out[w[i:i + n]] += 1
    return out


class NgramTfidf:
    def __init__(self, lo=3, hi=5):
        self.lo, self.hi = lo, hi
        self._cache = {}

    def fit(self, texts):
        texts = list(texts)
        df = Counter()
        for t in texts:
            df.update(set(charNgrams(t, self.lo, self.hi)))
        self.n = len(texts)
        self.idfOf = {g: smoothIdf(self.n, k) for g, k in df.items()}
        self.unseen = smoothIdf(self.n, 0)
        self._cache = {}
        return self

    def vec(self, text):
        if text not in self._cache:
            v = {g: (1 + math.log(c)) * self.idfOf.get(g, self.unseen)
                 for g, c in charNgrams(text, self.lo, self.hi).items()}
            norm = math.sqrt(sum(x * x for x in v.values()))
            self._cache[text] = {g: x / norm for g, x in v.items()} if norm else {}
        return self._cache[text]

    def cosine(self, a, b):
        va, vb = self.vec(a), self.vec(b)
        if len(va) > len(vb):
            va, vb = vb, va
        return min(1.0, sum(x * vb.get(g, 0.0) for g, x in va.items()))


class Ccn:
    def __init__(self, lexicon, ngramMin=3, ngramMax=5, useNgram=True, textMode="ccn"):
        if textMode not in ("ccn", "tfidf"):
            raise ValueError("textMode must be 'ccn' or 'tfidf'")
        self.lexicon = lexicon
        self.useNgram = useNgram
        self.textMode = textMode
        self.ngram = NgramTfidf(ngramMin, ngramMax)
        self.idf = None

    def prepare(self, report):
        if report.concepts is None:
            report.concepts = self.lexicon.concepts(report.text)
        return report

    def fit(self, devReports):
        """Fit concept IDF and n-gram IDF on development reports (each report once)."""
        reps = [self.prepare(r) for r in devReports]
        self.idf = ConceptIdf().fit(r.concepts for r in reps)
        self.ngram.fit(r.text for r in reps if r.text)
        return self

    def evidence(self, a, b):
        if self.idf is None:
            raise RuntimeError("call Ccn.fit(devReports) first")
        self.prepare(a)
        self.prepare(b)
        A, B = a.concepts, b.concepts
        sameLang = bool(a.lang) and a.lang == b.lang
        details = {
            "sameLanguage": sameLang, "langA": a.lang, "langB": b.lang,
            "shared": sorted(A & B), "onlyA": sorted(A - B), "onlyB": sorted(B - A),
            "ctA": sorted(c for c in A if c.startswith("CT_")),
            "ctB": sorted(c for c in B if c.startswith("CT_")),
            "tConcept": 0.0, "tNgram": 0.0, "reason": "",
        }
        if not a.text or not b.text:
            details["reason"] = "description missing"
            return Evidence("T", 0.0, 0, details)
        if self.textMode == "tfidf":
            tn = self.ngram.cosine(a.text, b.text)
            details.update(tNgram=tn, reason="A1: char n-gram TF-IDF cosine only (no CCN)")
            return Evidence("T", tn, 1, details)
        if not sameLang and (not A or not B):
            details["reason"] = "different languages and a concept set is empty"
            return Evidence("T", 0.0, 0, details)
        tc = tConcept(A, B, self.idf)
        tn = self.ngram.cosine(a.text, b.text) if (sameLang and self.useNgram) else 0.0
        details.update(tConcept=tc, tNgram=tn,
                       reason="max(T_concept, T_ngram)" if sameLang else "T_concept only (languages differ)")
        return Evidence("T", max(tc, tn), 1, details)

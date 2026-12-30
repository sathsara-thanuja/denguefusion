"""
G-MSTEF engine (Gated Multilingual Spatio-Temporal Evidence Fusion).

Plain Python package, no web code. One file per design element of Section 3.4.6:

  preprocess.py   pre-processing (Section 3.4.3): clean text, language tag, Report objects
  lexicon.py      BSCL lexicon: suffix stripping + longest-prefix lookup -> concept sets
  ccn.py          (a) Cross-lingual Concept Normalisation -> text evidence T, mask m_T
  spatial.py      (b) accuracy-adaptive spatial kernel G
  temporal.py     (c) status-aware temporal decay M
  context.py      (d) contextual similarity C
  fusion.py       (e) gated, coverage-aware fusion S, E
  decision.py     (f) three-way decision with deferral
  cluster.py      (g) incident clusters + blocking (geohash.py)
  pipeline.py     runs (a)-(e) for one pair: Gmstef.compare(a, b) -> FusionResult

Every evidence module returns an Evidence(name, score, mask, details) object, so the
fusion step can treat T, G, M, C the same way and each module can be switched off.
"""
from engine.evidence import Evidence  # noqa: F401
from engine.report import Report  # noqa: F401

__version__ = "0.7.0"

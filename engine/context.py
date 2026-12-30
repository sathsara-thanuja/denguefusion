"""
(d) Contextual similarity C and mask m_C.

  F = the structured fields that BOTH reports have (default fields: category, siteType, area)
  C = (1 / |F|) * sum_{f in F} 1[f_i == f_j]
  m_C = 0 if F is empty (then C = 0).

Values come from controlled lists (category, site type, administrative area such as the GN
division), so they are compared after trimming and case-folding only. A field is "missing" if it
is absent, None, NaN or an empty string; a missing field is left out of F, never filled in.
"""
import math

from engine.evidence import Evidence

DEFAULT_FIELDS = ("category", "siteType", "area")


def norm(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    s = str(v).strip().casefold()
    return s or None


class Context:
    def __init__(self, fields=DEFAULT_FIELDS):
        if not fields:
            raise ValueError("at least one field is needed")
        self.fields = tuple(fields)

    def evidence(self, a, b):
        sa, sb = a.structured or {}, b.structured or {}
        compared, matched = [], []
        for f in self.fields:
            va, vb = norm(sa.get(f)), norm(sb.get(f))
            if va is None or vb is None:
                continue
            compared.append(f)
            if va == vb:
                matched.append(f)
        details = {"compared": compared, "matched": matched,
                   "differ": [f for f in compared if f not in matched], "reason": ""}
        if not compared:
            details["reason"] = "no structured field present in both reports"
            return Evidence("C", 0.0, 0, details)
        details["reason"] = f"{len(matched)} of {len(compared)} fields match"
        return Evidence("C", len(matched) / len(compared), 1, details)

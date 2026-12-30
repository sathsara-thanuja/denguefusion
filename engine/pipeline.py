"""
One object that runs the evidence modules (a)-(d) and the fusion (e) for a pair of reports.
Which features are used comes from config (`features`), so P, the ablations and B4-style
runs all use the same engine (NFR-07).
"""
from engine.fusion import FEATURES


class Gmstef:
    def __init__(self, ccn, spatial, temporal, context, fusion, features=FEATURES):
        unknown = set(features) - set(FEATURES)
        if unknown:
            raise ValueError(f"unknown features {unknown}")
        self.ccn, self.spatial, self.temporal, self.context, self.fusion = ccn, spatial, temporal, context, fusion
        self.features = tuple(features)

    def prepare(self, report):
        return self.ccn.prepare(report)   # concepts are used by T, by the site class of G and by g_conf

    def evidence(self, a, b):
        self.prepare(a)
        self.prepare(b)
        out = {}
        if "T" in self.features:
            out["T"] = self.ccn.evidence(a, b)
        if "G" in self.features:
            out["G"] = self.spatial.evidence(a, b)
        if "M" in self.features:
            out["M"] = self.temporal.evidence(a, b)
        if "C" in self.features:
            out["C"] = self.context.evidence(a, b)
        return out

    def compare(self, a, b):
        """FusionResult (score S, coverage E, gates, contributions, evidence) for reports a and b."""
        return self.fusion.fuse(self.evidence(a, b))

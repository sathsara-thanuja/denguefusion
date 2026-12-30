"""
(e) Gated, coverage-aware fusion: fused score S and evidence coverage E.

  w_k   = base weights for k in {T, G, M, C}, non-negative, summing to 1
          (initial 0.35, 0.30, 0.20, 0.15 ; Table 3.4)
  m_k   = availability mask from each evidence module (a missing module counts as m_k = 0)
  E     = sum_k w_k * m_k                                (how much of the intended evidence exists)
  w'_k  = w_k * m_k / sum_l (w_l * m_l)                  (renormalised over available features)
  Gates (multiplicative, so other evidence cannot compensate them):
    g_space  = 0 if G is available and d_ij > kappa * sigma_ij, else 1        (kappa = 3)
    g_status = 0 if the earlier report was cleared before the later one (from module (c)), else 1
    g_conf   = 1 - rho if both reports name container types and the sets are disjoint, else 1 (rho = 0.5)
  S     = g_space * g_status * g_conf * sum_k (w'_k * s_k)
  If no feature is available (E = 0), S = 0.

Switches for the ablations (all from config, Section 3.6): gates can be turned off one by one,
and renormalise=False gives a plain weighted sum sum_k w_k * s_k (missing features count as 0),
which with no gates is the B4-style linear fusion.
"""
from dataclasses import dataclass, field

FEATURES = ("T", "G", "M", "C")
DEFAULT_WEIGHTS = {"T": 0.35, "G": 0.30, "M": 0.20, "C": 0.15}
ALL_GATES = ("space", "status", "conflict")


@dataclass
class FusionResult:
    score: float                 # S
    coverage: float              # E
    weights: dict                # w'_k actually used
    contributions: dict          # w'_k * s_k (before gates), for the explanation
    gates: dict                  # gate values g_space, g_status, g_conf
    triggered: list = field(default_factory=list)   # names of gates that fired
    missing: list = field(default_factory=list)     # features with m_k = 0
    base: float = 0.0            # sum_k w'_k * s_k before gates
    evidence: dict = field(default_factory=dict)    # the Evidence objects used (for the explanation)


def checkWeights(w):
    if set(w) != set(FEATURES):
        raise ValueError(f"weights need exactly {FEATURES}")
    if any(v < 0 for v in w.values()):
        raise ValueError("weights must be >= 0")
    if abs(sum(w.values()) - 1.0) > 1e-9:
        raise ValueError(f"weights must sum to 1, got {sum(w.values())}")
    return dict(w)


class Fusion:
    def __init__(self, weights=None, kappa=3.0, rho=0.5, gates=ALL_GATES, renormalise=True):
        self.weights = checkWeights(weights or DEFAULT_WEIGHTS)
        if kappa <= 0 or not 0 <= rho <= 1:
            raise ValueError("need kappa > 0 and 0 <= rho <= 1")
        unknown = set(gates) - set(ALL_GATES)
        if unknown:
            raise ValueError(f"unknown gates {unknown}")
        self.kappa, self.rho, self.gates, self.renormalise = kappa, rho, tuple(gates), renormalise

    def gateValues(self, ev):
        g = {"space": 1.0, "status": 1.0, "conflict": 1.0}
        G, M, T = ev.get("G"), ev.get("M"), ev.get("T")
        if "space" in self.gates and G is not None and G.mask == 1:
            ratio = G.details.get("dOverSigma")
            if ratio is not None and ratio > self.kappa:
                g["space"] = 0.0
        if "status" in self.gates and M is not None and M.details.get("statusReset"):
            g["status"] = 0.0
        if "conflict" in self.gates and T is not None:
            ctA, ctB = set(T.details.get("ctA", [])), set(T.details.get("ctB", []))
            if ctA and ctB and not (ctA & ctB):
                g["conflict"] = 1.0 - self.rho
        return g

    def fuse(self, evidence):
        """evidence: dict like {"T": Evidence, "G": Evidence, ...}; absent keys count as missing."""
        w = self.weights
        mask = {k: (evidence[k].mask if k in evidence else 0) for k in FEATURES}
        s = {k: (evidence[k].score if k in evidence else 0.0) for k in FEATURES}
        coverage = sum(w[k] * mask[k] for k in FEATURES)
        if self.renormalise:
            used = {k: (w[k] * mask[k] / coverage if coverage > 0 else 0.0) for k in FEATURES}
        else:
            used = {k: w[k] * mask[k] for k in FEATURES}
        contributions = {k: used[k] * s[k] for k in FEATURES}
        base = sum(contributions.values())
        g = self.gateValues(evidence)
        score = g["space"] * g["status"] * g["conflict"] * base
        return FusionResult(score=min(1.0, score), coverage=coverage, weights=used,
                            contributions=contributions, gates=g, base=base,
                            triggered=[k for k, v in g.items() if v < 1.0],
                            missing=[k for k in FEATURES if mask[k] == 0], evidence=dict(evidence))

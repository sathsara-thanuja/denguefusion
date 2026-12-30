"""Common return type of every evidence module (T, G, M, C)."""
from dataclasses import dataclass, field


@dataclass
class Evidence:
    name: str            # "T", "G", "M" or "C"
    score: float         # s_k in [0, 1]
    mask: int            # m_k: 1 = feature could be computed validly for this pair, 0 = missing
    details: dict = field(default_factory=dict)  # intermediate values, used by the explanation

    def __post_init__(self):
        if self.mask not in (0, 1):
            raise ValueError("mask must be 0 or 1")
        if not 0.0 <= self.score <= 1.0 + 1e-9:
            raise ValueError(f"{self.name} score {self.score} is outside [0, 1]")
        if self.mask == 0:
            self.score = 0.0  # a missing feature never adds evidence

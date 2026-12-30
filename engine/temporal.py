"""
(c) Life-cycle-based, status-aware temporal decay: temporal similarity M and mask m_M.

  dt      = |t_i - t_j| in days (fractions allowed: 6 hours = 0.25 days)
  M       = exp(-dt / lambda)
  lambda  = decay constant in days. Initial value 7 days: the Aedes aquatic stage (egg hatch to
            adult emergence) takes roughly 7-10 days in tropical temperatures, so after about one
            aquatic cycle the evidence that two reports describe the same breeding event has
            dropped to e^-1 = 0.37. Tuned later on the grid {3, 5, 7, 10, 14} (Table 3.4).
  Status reset: if the EARLIER report was closed as "Cleared" before the later report was
            submitted (closedAt <= t_later), the later one is a potential recurrence: M = 0 and
            details["statusReset"] = True (module (e) turns this into the status gate g_status = 0).
  m_M = 0 if either timestamp is missing.

Both timestamps must be in the same time zone (preprocessing converts to Sri Lanka time, UTC+05:30).
"""
import math

from engine.evidence import Evidence

DEFAULT_LAMBDA_DAYS = 7.0
CLEARED = "Cleared"


def deltaDays(t1, t2):
    return abs((t2 - t1).total_seconds()) / 86400.0


def decay(dtDays, lam):
    if lam <= 0:
        raise ValueError("lambda must be > 0")
    return math.exp(-dtDays / lam)


def isStatusReset(earlier, later):
    """True if the earlier report was closed as Cleared before the later one was submitted."""
    return (earlier.status == CLEARED and earlier.closedAt is not None
            and later.reportedAt is not None and earlier.closedAt <= later.reportedAt)


class Temporal:
    def __init__(self, lam=DEFAULT_LAMBDA_DAYS, statusAware=True):
        """statusAware=False (ablation): ignore report status, never reset."""
        if lam <= 0:
            raise ValueError("lambda must be > 0")
        self.lam = lam
        self.statusAware = statusAware

    def evidence(self, a, b):
        details = {"deltaDays": None, "lambdaDays": self.lam, "statusReset": False,
                   "earlier": None, "reason": ""}
        if a.reportedAt is None or b.reportedAt is None:
            details["reason"] = "timestamp missing"
            return Evidence("M", 0.0, 0, details)
        earlier, later = (a, b) if a.reportedAt <= b.reportedAt else (b, a)
        dt = deltaDays(a.reportedAt, b.reportedAt)
        details.update(deltaDays=dt, earlier=earlier.reportId)
        if self.statusAware and isStatusReset(earlier, later):
            details.update(statusReset=True,
                           reason=f"{earlier.reportId} was cleared before {later.reportId} was submitted")
            return Evidence("M", 0.0, 1, details)
        details["reason"] = "exp(-dt / lambda)"
        return Evidence("M", decay(dt, self.lam), 1, details)

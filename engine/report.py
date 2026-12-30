"""One citizen report, after pre-processing. Fields that a module does not need may be None."""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Report:
    reportId: str
    text: str = ""                       # cleaned description (preprocess.cleanText)
    rawText: str = ""                    # original description, kept for display
    lang: str = ""                       # "si", "ta", "en", "rom" or "" if unknown
    lat: Optional[float] = None          # used by (b)
    lon: Optional[float] = None
    accuracyM: Optional[float] = None    # GPS accuracy radius in metres, (b)
    reportedAt: Optional[datetime] = None  # Sri Lanka time, (c)
    status: Optional[str] = None         # Submitted / Being checked / Site inspected / Cleared, (c)
    closedAt: Optional[datetime] = None  # when it was closed as cleared, (c)
    structured: dict = field(default_factory=dict)  # category, siteType, area ... for (d)
    missing: list = field(default_factory=list)     # names of fields flagged as missing
    concepts: Optional[frozenset] = None  # filled by ccn (a)

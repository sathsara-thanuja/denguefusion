"""
(b) Accuracy-adaptive spatial kernel: spatial similarity G and availability mask m_G.

  d_ij      = Haversine distance in metres (Earth radius 6,371,000 m)
  a_i, a_j  = reported GPS accuracy radii in metres; if one is missing, a_0 (default 30 m) is
              used for it and the pair is flagged (details["accuracyDefaulted"] = True)
  sigma_site = site-scale constant from the site class of the pair (Table 3.4):
              point 5 m, property 20 m, large landmark 50 m
  sigma_ij  = sqrt(a_i^2 + a_j^2 + sigma_site^2)
  G         = exp(-d_ij^2 / (2 * sigma_ij^2))
  m_G = 0 if any of the four coordinates is missing (then G = 0).

Site class of one report: structured["siteClass"] if given ("point", "property", "large"),
otherwise from its BSCL concepts: a large-landmark concept -> "large", else a property-scale
container -> "property", else a point container -> "point", else no class.
Site class of a pair: the larger of the two reports' classes (two reports may describe the same
site at different scales, so the more tolerant one is used); if neither has a class, DEFAULT_CLASS.

details also holds d / sigma_ij, which the spatial veto gate of module (e) uses (g_space = 0 if
d_ij > kappa * sigma_ij).
"""
import math

from engine.evidence import Evidence

EARTH_RADIUS_M = 6371000.0
DEFAULT_ACCURACY_M = 30.0                                     # a_0
SITE_SCALE_M = {"point": 5.0, "property": 20.0, "large": 50.0}  # sigma_site, initial values
CLASS_ORDER = ("point", "property", "large")
DEFAULT_CLASS = "property"

LARGE_CONCEPTS = frozenset({
    "LM_SCHOOL", "LM_TEMPLE", "LM_CHURCH", "LM_MOSQUE", "LM_HOSPITAL", "LM_MARKET", "LM_PLAYGROUND",
    "LM_RAILWAY_STATION", "LM_BUS_STAND", "LM_CONSTRUCTION_SITE", "LM_EMPTY_LAND", "CT_CANAL"})
PROPERTY_CONCEPTS = frozenset({
    "CT_TANK", "CT_WELL", "CT_GUTTER", "CT_DRAIN", "CT_PIT", "CT_GARBAGE", "LM_SHOP", "LM_JUNCTION"})
POINT_CONCEPTS = frozenset({
    "CT_TYRE", "CT_FLOWER_POT", "CT_POT_TRAY", "CT_COCONUT_SHELL", "CT_DISCARDED_CONTAINER"})


def haversine(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def siteClassOf(report):
    given = (report.structured or {}).get("siteClass")
    if given:
        if given not in SITE_SCALE_M:
            raise ValueError(f"unknown siteClass {given!r}")
        return given
    c = report.concepts or frozenset()
    if c & LARGE_CONCEPTS:
        return "large"
    if c & PROPERTY_CONCEPTS:
        return "property"
    if c & POINT_CONCEPTS:
        return "point"
    return None


def pairSiteClass(a, b):
    classes = [k for k in (siteClassOf(a), siteClassOf(b)) if k]
    if not classes:
        return DEFAULT_CLASS
    return max(classes, key=CLASS_ORDER.index)


def pairSigma(accA, accB, sigmaSite):
    return math.sqrt(accA ** 2 + accB ** 2 + sigmaSite ** 2)


def kernel(d, sigma):
    return math.exp(-(d ** 2) / (2 * sigma ** 2))


class Spatial:
    def __init__(self, siteScale=None, defaultAccuracy=DEFAULT_ACCURACY_M, adaptive=True,
                 fixedSigma=None):
        """adaptive=False (ablation A2): ignore GPS accuracy and site class, use fixedSigma."""
        self.siteScale = dict(SITE_SCALE_M if siteScale is None else siteScale)
        self.defaultAccuracy = defaultAccuracy
        self.adaptive = adaptive
        self.fixedSigma = fixedSigma if fixedSigma is not None else pairSigma(
            defaultAccuracy, defaultAccuracy, self.siteScale[DEFAULT_CLASS])

    def evidence(self, a, b):
        details = {"distanceM": None, "sigmaM": None, "dOverSigma": None, "accA": None, "accB": None,
                   "accuracyDefaulted": False, "siteClass": None, "reason": ""}
        if None in (a.lat, a.lon, b.lat, b.lon):
            details["reason"] = "coordinate missing"
            return Evidence("G", 0.0, 0, details)
        d = haversine(a.lat, a.lon, b.lat, b.lon)
        if self.adaptive:
            accA = a.accuracyM if a.accuracyM is not None else self.defaultAccuracy
            accB = b.accuracyM if b.accuracyM is not None else self.defaultAccuracy
            cls = pairSiteClass(a, b)
            sigma = pairSigma(accA, accB, self.siteScale[cls])
            details.update(accA=accA, accB=accB, siteClass=cls,
                           accuracyDefaulted=a.accuracyM is None or b.accuracyM is None)
        else:
            sigma = self.fixedSigma
        g = kernel(d, sigma)
        details.update(distanceM=d, sigmaM=sigma, dOverSigma=d / sigma,
                       reason="adaptive kernel" if self.adaptive else "fixed sigma")
        return Evidence("G", g, 1, details)

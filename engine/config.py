"""
Build the G-MSTEF engine (P) and its ablations (A1-A4) from one configuration dict, so the
frozen parameters in config/frozenParams.json are the ONLY source of settings for the final
test run (weeks 17-18) and for the prototype (NFR-07: every variant from config alone).

A method entry of config/frozenParams.json looks like:
  {"textMode": "ccn", "ngramMin": 3, "ngramMax": 5,
   "weights": {"T": 0.35, "G": 0.30, "M": 0.20, "C": 0.15},
   "adaptiveSpatial": true, "sigmaSiteM": {"point": 5, "property": 20, "large": 50},
   "fixedSigmaM": null, "defaultAccuracyM": 30,
   "lambdaDays": 7, "statusAware": true,
   "kappa": 3, "rho": 0.5, "gates": ["space", "status", "conflict"], "renormalise": true,
   "binaryThreshold": 0.41, "eMin": 0.5, "thetaLow": 0.23, "thetaHigh": 0.45, "beta": 0.2,
   "phi": 0.5}
"""
import json

from engine.ccn import Ccn
from engine.context import Context
from engine.fusion import Fusion
from engine.pipeline import Gmstef
from engine.spatial import Spatial
from engine.temporal import Temporal

ENGINE_METHODS = ("P", "A1", "A2", "A3", "A4")


def loadConfig(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def buildEngine(cfg, lexicon, devReports):
    """Gmstef object for one method entry. CCN IDFs are fitted on devReports (train split)."""
    ccn = Ccn(lexicon, cfg.get("ngramMin", 3), cfg.get("ngramMax", 5),
              textMode=cfg.get("textMode", "ccn")).fit(devReports)
    spatial = Spatial(siteScale=cfg.get("sigmaSiteM"), defaultAccuracy=cfg.get("defaultAccuracyM", 30.0),
                      adaptive=cfg.get("adaptiveSpatial", True), fixedSigma=cfg.get("fixedSigmaM"))
    temporal = Temporal(lam=cfg.get("lambdaDays", 7.0), statusAware=cfg.get("statusAware", True))
    fusion = Fusion(weights=cfg.get("weights"), kappa=cfg.get("kappa", 3.0), rho=cfg.get("rho", 0.5),
                    gates=tuple(cfg.get("gates", ("space", "status", "conflict"))),
                    renormalise=cfg.get("renormalise", True))
    return Gmstef(ccn, spatial, temporal, Context(), fusion)

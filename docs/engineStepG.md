# DengueFusion: G-MSTEF engine, step 7 = module (g) incident clusters + blocking

Zip eke engine eka sampurnen: (a) to (g). Repo root ekata extract karanna.

## Install saha run (PowerShell)

```
cd C:\denguefusion
Expand-Archive -Path $HOME\Downloads\denguefusion_engine_g.zip -DestinationPath C:\denguefusion -Force
venv\Scripts\activate
python -m unittest discover -s tests -p "test*.py" -v
python experiments\simulateStream.py
python experiments\simulateStream.py --noBlocking
python experiments\simulateStream.py --deferPolicy oracle
```

Aluth files: `engine\geohash.py` (own geohash, package ona naha), `engine\cluster.py`, `engine\pipeline.py`,
`tests\testCluster.py`, `experiments\simulateStream.py`, `docs\engineStepG.md`.
Update: `engine\__init__.py` (0.7.0), `engine\fusion.py` (FusionResult eke `evidence` field ekak witharai; S wenas naha).
`runEngine.py` wenas naha (P-f output kalin widihatama: auto F1 0.970).

## Expected output (dummy data, seed 42 split)

- Tests: `Ran 138 tests ... OK` (120 parana + 18 aluth)
- `simulateStream.py` (val, blocking on, deferred -> new cluster):
```
=== Stream simulation on val: 147 reports, 65 true incidents ===
  theta_low 0.23, theta_high 0.45, phi 0.5, E_min 0.5, lambda 7 d, blocking on, deferred -> new
  Decisions: Duplicate 80, Possible Duplicate 8, Non-Duplicate 59
  Clusters made: 67 (true 65)
  B-cubed  Precision 0.966   Recall 0.943   F1 0.955
  Comparisons per report: mean 2.09, max 12, total 307 (all-pairs would be 10731)
  Time per report: mean ... ms, 95th percentile ... ms      <- obe machine eka anuwa wenas wenawa
  Blocking recall: 1.000 of 126 true same-site (later, earlier) pairs fall in the 3x3 cells and the 21-day window
```
- `--noBlocking` -> comparisons mean 73.00 (total 10731), B-cubed F1 0.955 (wenas naha): blocking eken comparisons 35 gunayakin adu, kisi duplicate ekak nathi wenne naha
- `--deferPolicy oracle` -> clusters 61, B-cubed Precision 0.966, Recall 1.000, F1 0.983 (PHI deferred 8 hariyata decide kalot)

## Module (g) rules (Section 3.4.6 (g), Algorithm 1)

- Blocking: r eke geohash-7 cell + 8 neighbours, |dt| <= 3 lambda (21 days)
- Hama candidate cluster ekakatama S(r, medoid) saha f_K = |{q : S(r, q) >= theta_low}| / |K|; wadima S eka thiyena cluster eka best
- E < E_min -> Possible ; S >= theta_high saha f_K >= phi -> Duplicate (cluster ekata ekathu wenawa) ;
  S >= theta_high, f_K < phi -> Possible (anti-chaining) ; S >= theta_low -> Possible ; nathnam Non-Duplicate (aluth cluster)
- Medoid = anith members ekka S ekathuwa wadima member (tie: kalin add une)
- Possible Duplicate: PHI decide karana kan aluth cluster ekak (`--deferPolicy new`); `oracle` = perfect PHI
- Truth incident = answer_key.csv eke site_id. B-cubed P/R/F1 = Phase 9 cluster scores.
- theta_low 0.23 / theta_high 0.45 enne (f) diagnostic eken. Tune karanne Weeks 13-14 (phi grid {0.3, 0.5, 0.7}).

## Thesis note

- Blocking recall 1.000: dummy eke duplicates site eken 50 m athule, days 10 athule, e nisa okkoma 3x3 cells + 21 days athule.
  Real data eke GPS weak nam (40 m+) meka adu wenna puluwan: eeka RQ4 / TG6 eke measure karanna.
- phi 0.3 / 0.5 dummy eke wenasak naha (anti-chaining case ekak dummy eke naha; test eken check kala).
- Engine eka dan sampurnai: (a) to (g). Ilaga roadmap step eka Weeks 13-14 tuning (grid search Table 3.4, same budget for baselines)
  saha parameter freeze.

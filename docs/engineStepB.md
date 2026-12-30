# DengueFusion: G-MSTEF engine, step 2 = module (b) spatial kernel G

Me zip eke (a) saha (b) dekama thiyenawa (full engine eka). Zip eka repo root ekata (`C:\denguefusion`) extract karanna.

## Install (PowerShell)

Zip eka Downloads walata download kala kiyala hithamu:
```
cd C:\denguefusion
Expand-Archive -Path $HOME\Downloads\denguefusion_engine_b.zip -DestinationPath C:\denguefusion -Force
```
Eeta passe me folders thiyenna ona (aluth ewa *):
```
C:\denguefusion\engine\spatial.py         * module (b)
C:\denguefusion\engine\__init__.py          (version 0.2.0)
C:\denguefusion\engine\ccn.py, lexicon.py, preprocess.py, report.py, evidence.py  (wenas naha)
C:\denguefusion\tests\testSpatial.py      * hand-calculated tests for (b)
C:\denguefusion\experiments\runEngine.py    (update: --modules, --diagnose, --fixedSigma)
C:\denguefusion\lexicon\bsclV1.csv          (wenas naha)
```
`C:\denguefusion\engine\engine\` wage folder ekak hedila nam, extract eka waradi thanata giyai: eka delete karala
uda command eka `-DestinationPath C:\denguefusion` ekkama aye run karanna.

## Run

```
cd C:\denguefusion
venv\Scripts\activate
python -m unittest discover -s tests -p "test*.py" -v
python experiments\runEngine.py
python experiments\runEngine.py --fixedSigma
```

## Expected output (dummy data, seed 42 split)

- Tests: `Ran 69 tests ... OK` (52 parana + 17 aluth)
- `runEngine.py` (modules a,b, diagnose b):
  - mean G: dup_cross_lang 0.79, dup_same_lang 0.73, neg_diff_type 0.02, neg_same_type 0.05
  - default accuracy a_0 = 30 m use une: 165 of 165 ; site classes: large 127, property 33, point 5
  - **P-b (G only)**, G >= 0.33 -> Precision 0.958, Recall 0.986, **F1 0.971** (TP 68, FP 3, FN 1, TN 93)
- `--fixedSigma` (ablation A2, eka fixed sigma = 46.9 m): G >= 0.12 -> F1 0.979 (B1 ekata samanai)
- `--diagnose a`: T only, F1 0.747 (kalin widihatama)

## Module (b) formulas (Section 3.4.6 (b))

- d_ij = Haversine distance (R = 6,371,000 m)
- a_i, a_j = GPS accuracy (m). Naththam a_0 = 30 m use karala pair eka flag karanawa (`accuracyDefaulted`)
- sigma_site = point 5 m, property 20 m, large landmark 50 m (Table 3.4)
- sigma_ij = sqrt(a_i^2 + a_j^2 + sigma_site^2)
- G = exp(-d_ij^2 / (2 sigma_ij^2))
- m_G = 0 coordinate ekak hari naththam
- `dOverSigma` = d / sigma_ij details eke thiyenawa; (e) eke spatial veto eka (d > kappa sigma) eeka use karanawa

Site class eka: `structured["siteClass"]` thiyenawa nam eeka. Naththam BSCL concepts walin:
LM_SCHOOL / TEMPLE / MARKET / ... / CT_CANAL -> large; CT_TANK / WELL / DRAIN / GUTTER / PIT ... -> property;
CT_TYRE / FLOWER_POT / COCONUT_SHELL ... -> point. Pair ekata reports dekenma loku class eka. Concepts naththam property.

## Adaptive kernel eka fixed ekata wada hondai naththe ai (important)

Dummy data eken H2 (accuracy-adaptive kernel help karanawada) test karanna ba:
1. GPS accuracy column ekak naha, e nisa hama pair ekakatama a_0 = 30 m. "Accuracy-adaptive" kotasa wada karanne naha.
2. Dummy generator eka text eke landmark eka random widihata danawa; site eka physically loku nemei. E nisa
   "large" (50 m) class eka 3 negatives ta wadi tolerance ekak denawa (FP 3), saha "point" (5 m) class eka
   71 m duplicate ekak miss karanawa (FN 1).
Me nisa dummy eke adaptive (0.971) < fixed (0.979). Real benchmark eke reports wala accuracy radius (5 m, 40 m ...)
saha real site sizes thiyenna ona (roadmap Phase 2, step 3). Eeta passe witharai H2 ganna puluwan.
Generator eka wenas kale naha. sigma_site values tune karanne Weeks 13-14 di.

## Outputs

- `experiments\results\gmstefValEvidence.csv` - hama val pair ekakatama T saha G columns (distanceM, sigmaM, dOverSigma, siteClass ...)
- `gmstefBValPredictions.csv`, `gmstefBValErrors.csv`, `gmstefBInfo.json` (G only); A files (T only) `--diagnose a` eken
- `resultsLog.csv` eke "P-b (G only)" row eka, note eke "diagnostic ... not frozen"

## Ilaga module

(c) temporal decay M: `engine\temporal.py`, M = exp(-dt / lambda), status reset. Dummy data eke status column naha,
e nisa status gate eka tests walin witharai check karanna puluwan.

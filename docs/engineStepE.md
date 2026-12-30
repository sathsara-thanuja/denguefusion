# DengueFusion: G-MSTEF engine, step 5 = module (e) gated, coverage-aware fusion

Zip eke engine eka sampurnen thiyenawa: (a) to (e). Repo root ekata extract karanna.

## Install saha run (PowerShell)

```
cd C:\denguefusion
Expand-Archive -Path $HOME\Downloads\denguefusion_engine_e.zip -DestinationPath C:\denguefusion -Force
venv\Scripts\activate
python -m unittest discover -s tests -p "test*.py" -v
python experiments\runEngine.py
python experiments\runEngine.py --gates none
```

Aluth files: `engine\fusion.py`, `tests\testFusion.py`, `docs\engineStepE.md`.
Update: `engine\__init__.py` (version 0.5.0), `experiments\runEngine.py` (module e; `--weights`, `--kappa`, `--rho`,
`--gates`, `--noRenormalise`).

## Expected output (dummy data, seed 42 split)

- Tests: `Ran 109 tests ... OK` (93 parana + 16 aluth)
- `runEngine.py` (modules a,b,c,d,e ; diagnose e), kalin lines walata amatharawa:
  - `(e) val pairs with mE = 0: 0 of 165`
  - `(e) mean S on val by pair type: dup_cross_lang 0.60, dup_same_lang 0.67, neg_diff_type 0.01, neg_same_type 0.13`
  - `(e) mean coverage E: 0.85; gates fired: space 78, conflict 63`
  - **P-e (fused S)**, S >= 0.33 -> Precision 0.932, Recall 0.986, **F1 0.958** (TP 68, FP 5, FN 1, TN 91)
- `--gates none` -> F1 0.925 (TP 68, FP 10)   <- gates 3 eka FP 10 -> 5 ta adu karanawa
- `--fixedSigma` -> F1 0.965 ; `--weights 0.2,0.5,0.15,0.15` -> F1 0.965 ; `--modules b,c,e` (text naha) -> F1 0.951

## Module (e) formulas (Section 3.4.6 (e))

- E = sum w_k m_k ; w'_k = w_k m_k / sum w_l m_l (initial w = 0.35, 0.30, 0.20, 0.15)
- g_space = 0 if G thiyenawa saha d > kappa sigma (kappa 3; d = 3 sigma hariyatama nam veto naha)
- g_status = 0 if (c) eke statusReset
- g_conf = 1 - rho if reports dekema container types thiyenawa saha ewa ekakwath match wenne naha (rho 0.5)
- S = g_space g_status g_conf sum w'_k s_k ; E = 0 nam S = 0
- `--modules` eken module ekak ain kalama eeka m_k = 0 widihata ganna nisa ablations config eken witharai run wenawa.
- `--gates none --noRenormalise` = B4-style linear sum (H4 compare karanna).

## B4 (0.979) ta wada adu ai? (thesis note)

- B4 eke weights saha threshold val eke **tune** karapu ewa. P-e eke thiyenne proposal eke **initial** weights (tune kale naha).
  Weeks 13-14 di same grid budget ekka tune karala thamai compare karanna ona (rule 2).
- Waradi 6 walin 5ma neg_same_type: eka type eka, 78-141 m durin, text eka godak samanai. Dummy eke "large" site class eka
  (sigma 65.6 m) nisa veto eka wadi wenne naha (141 / 65.6 = 2.15 < 3). Real data eke site sizes hari nam meka wenas wenawa.
- Gates witharak FP 10 -> 5 adu karanawa: H3 ekata hondai pennumak (val, diagnostic).

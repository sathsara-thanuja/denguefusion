# DengueFusion: G-MSTEF engine, step 4 = module (d) context C

Zip eke engine eka sampurnen thiyenawa: (a) + (b) + (c) + (d). Repo root ekata extract karanna.

## Install saha run (PowerShell)

```
cd C:\denguefusion
Expand-Archive -Path $HOME\Downloads\denguefusion_engine_d.zip -DestinationPath C:\denguefusion -Force
venv\Scripts\activate
python -m unittest discover -s tests -p "test*.py" -v
python experiments\runEngine.py
python experiments\runEngine.py --diagnose b
```

Aluth files: `engine\context.py`, `tests\testContext.py`, `docs\engineStepD.md`.
Update: `engine\__init__.py` (version 0.4.0), `experiments\runEngine.py` (module d; optional `category_a/_b`,
`site_type_a/_b`, `area_a/_b` columns kiyawanawa).

## Expected output (dummy data, seed 42 split)

- Tests: `Ran 93 tests ... OK` (86 parana + 7 aluth)
- `runEngine.py` (modules a,b,c,d ; diagnose d):
  - (a), (b), (c) lines kalin widihatama
  - `(d) val pairs with mC = 0: 165 of 165`
  - `(d) C is missing for every pair, so there is nothing to average`
  - `(d) mC = 0 for all 165 val pairs: this data has no category / site_type / area columns. No diagnostic score is logged.`
  - F1 ekak print wenne naha, resultsLog.csv ekata row ekak add wenne naha (me hariyatama balaporoththu wenna ona de)
- `--diagnose b` -> F1 0.971 ; `--diagnose a` -> 0.747 ; `--diagnose c` -> 0.674

## Module (d) formula (Section 3.4.6 (d))

- F = reports dekema thiyena structured fields (category, siteType, area)
- C = (1/|F|) * sum 1[f_i == f_j] ; values trim + case-fold karala compare karanawa
- m_C = 0 F his nam. Field ekak naththam eka F walin ain wenawa, fill karanne naha.
- Proposal Figure 3.10 example (container + place type match, GN division wenas) -> C = 2/3, test ekak widihata thiyenawa.

## Dummy data eka gana

Dummy generator eke category / site type / area columns naha (generator eka wenas kale naha). E nisa C hama pair ekatama
missing. Meka (e) eke coverage E test karanna hondai: C naththam E = 1 - w_C = 0.85 (initial weights walin), weights
T, G, M walata renormalise wenawa. Real benchmark eke citizen form eken (Figure 3.8) category saha site type enawa.

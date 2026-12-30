# DengueFusion: G-MSTEF engine, step 3 = module (c) temporal decay M

Zip eke engine eka sampurnen thiyenawa: (a) + (b) + (c). Repo root ekata extract karanna.

## Install saha run (PowerShell)

```
cd C:\denguefusion
Expand-Archive -Path $HOME\Downloads\denguefusion_engine_c.zip -DestinationPath C:\denguefusion -Force
venv\Scripts\activate
python -m unittest discover -s tests -p "test*.py" -v
python experiments\runEngine.py
```

Aluth files: `engine\temporal.py`, `tests\testTemporal.py`, `docs\engineStepC.md`.
Update unu files: `engine\__init__.py` (version 0.3.0) saha `experiments\runEngine.py` (module c, `--lambdaDays`, `--noStatus`,
optional `status_a/_b`, `closed_at_a/_b`, `accuracy_m_a/_b` columns).

## Expected output (dummy data, seed 42 split)

- Tests: `Ran 86 tests ... OK` (69 parana + 17 aluth)
- `runEngine.py` (modules a,b,c ; diagnose c):
  - mean M: dup_cross_lang 0.51, dup_same_lang 0.57, neg_diff_type 0.38, neg_same_type 0.60
  - lambda = 7 days; status resets: 0 of 165 (no status column in this data)
  - **P-c (M only)**, M >= 0.32 -> Precision 0.534, Recall 0.913, **F1 0.674** (TP 63, FP 55, FN 6, TN 41)
- `--diagnose a` -> F1 0.747 ; `--diagnose b` -> F1 0.971 (kalin widihatama)

## Module (c) formulas (Section 3.4.6 (c))

- dt = |t_i - t_j| days walin (paya 6 = 0.25 days)
- M = exp(-dt / lambda), lambda = 7 days initial (Aedes aquatic stage ~7-10 days; grid {3, 5, 7, 10, 14} Weeks 13-14 di)
- Status reset: **kalin** report eka "Cleared" widihata close karala (closedAt <= passe report eke time) nam,
  M = 0, `statusReset` = True. (e) eke g_status gate eka meka use karanawa.
- m_M = 0 timestamp ekak naththam. Reset eke m_M = 1 (evidence thiyenawa, eeka "aluth incident" kiyala kiyanawa).
- Proposal Figure 3.10 eke example eka (2 h 11 min -> M = 0.99) test ekak widihata thiyenawa (0.987088).

## M witharak weak ai (thesis note)

- Dummy eke duplicates days 0-10 athara pathirila thiyenawa, hard negatives ±4 days athule. E nisa time witharak
  bera ganna ba (neg_same_type mean M 0.60 > duplicates 0.51-0.57). M eka thani evidence ekak nemei; fusion (e) eke
  T saha G ekka thamai wada karanne.
- M-only threshold sweep eke lambda wenas kalath F1 wenas wenne naha (exp monotonic nisa, threshold eka witharai maru wenne).
  lambda wedagath wenne fusion eke weights ekka.
- Dummy data eke status column naha, e nisa status gate eka unit tests walin witharai check wenne. Real benchmark eke
  recurrence pairs (Cleared karata passe aluth report) danna ona (roadmap Phase 2, step 4).

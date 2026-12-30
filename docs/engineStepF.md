# DengueFusion: G-MSTEF engine, step 6 = module (f) three-way decision

Zip eke engine eka sampurnen: (a) to (f). Repo root ekata extract karanna.

## Install saha run (PowerShell)

```
cd C:\denguefusion
Expand-Archive -Path $HOME\Downloads\denguefusion_engine_f.zip -DestinationPath C:\denguefusion -Force
venv\Scripts\activate
python -m unittest discover -s tests -p "test*.py" -v
python experiments\runEngine.py
python experiments\runEngine.py --beta 0
```

Aluth files: `engine\decision.py`, `tests\testDecision.py`, `docs\engineStepF.md`.
Update: `engine\__init__.py` (version 0.6.0), `experiments\runEngine.py` (module f; `--eMin`, `--beta`,
`--thetaLow`, `--thetaHigh`; outputs `gmstefFValDecisions.csv`, `threeWayLog.csv`).

## Expected output (dummy data, seed 42 split)

- Tests: `Ran 120 tests ... OK` (109 parana + 11 aluth)
- `runEngine.py` (modules a-f ; diagnose f), (a)-(e) lines kalin widihatama, eeta passe:
```
=== P-f (three-way) on val (165 pairs) ===
  theta_low 0.23, theta_high 0.45, E_min 0.5, review budget beta 20% (chosen on val, diagnostic)
  Deferred to PHI: 7 (4.2%)  [low coverage 0, review band 7]  real duplicates among them: 4
  Automatic decisions: 158  Precision 0.942   Recall 1.000   F1 0.970
  TP 65  FP 4  FN 0  TN 89  (automatic pairs only)
  Decisions by pair type:
    dup_cross_lang  n=  39  Duplicate 37, Possible Duplicate 2, Non-Duplicate 0
    dup_same_lang   n=  30  Duplicate 28, Possible Duplicate 2, Non-Duplicate 0
    neg_diff_type   n=  65  Duplicate 0, Possible Duplicate 0, Non-Duplicate 65
    neg_same_type   n=  31  Duplicate 4, Possible Duplicate 3, Non-Duplicate 24
```
- `--beta 0` (deferral naha) -> theta 0.41 / 0.41, auto F1 0.958 (= P-e)
- `--thetaLow 0.3 --thetaHigh 0.6` -> 33 deferred (20.0%), auto F1 0.937
- `--eMin 0.9` -> pairs 165ma E = 0.85 < 0.9 nisa budget eka ikmawenawa: script eka message ekak dila nawathinawa (hariyai)

## Module (f) rules (Section 3.4.6 (f))

- E < E_min -> Possible Duplicate (insufficient evidence) ; S >= theta_high -> Duplicate ;
  S >= theta_low -> Possible Duplicate (review band) ; nathnam Non-Duplicate
- theta_low, theta_high: val eke grid 0.01-0.99, deferral rate <= beta (20%) athule auto F1 max.
  Tie: F1 -> adu deferral -> wadi theta_high -> wadi theta_low.
- Auto metrics = defer nokarapu pairs witharai. resultsLog.csv ekata "P-f (auto merges only)" row eka
  (Duplicate = 1, deferred + Non = 0, e kiyanne deferred pairs auto merge wenne naha).
- Proposal examples tests widihata: Figure 3.10 (S 0.78 < theta_high 0.80 -> Possible Duplicate),
  Figure 3.9 R-1037 (score wadi, E adu -> defer).

## Thesis note

- Deferral 4.2% witharai, budget 20% ta godak adui. Deferred 7n 4ma real duplicates: PHI ta yanne athwa amaru pairs.
- Auto F1 0.970 > P-e binary 0.958: deferral eken FP 5 -> 4, FN 1 -> 0. Hama ekakma initial weights (tune kale naha).
- Dummy eke E hama pair ekatama 0.85 (C naha), e nisa low-coverage deferral eka test walin witharai check wenne.

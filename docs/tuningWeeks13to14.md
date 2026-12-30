# DengueFusion: Weeks 13-14 = okkoma methods validation eke tune karala parameters freeze kirima

Zip eka repo root ekata extract karanna (engine_g + step1 baselines thiyena `C:\denguefusion` ekata).
Test split eka **open kale naha** (`testUnsealLog.txt` hadune naha). Tune kale `val.csv` eke witharai.

## Install saha run (PowerShell)

```
cd C:\denguefusion
Expand-Archive -Path $HOME\Downloads\denguefusion_tuning.zip -DestinationPath C:\denguefusion -Force
venv\Scripts\activate
python -m unittest discover -s tests -p "test*.py" -v
python experiments\tuneAll.py
```

`tuneAll.py` eka ~30 s. Eka parak run unama `config\frozenParams.json` hadenawa; aye run kalot nawathinawa
(`--force` dammoth witharai re-freeze, eka `freezeBreakLog.txt` eke log wenawa).
Baseline scripts (`b1...b4`) dan tuning mode eke run karanna bae (frozen nisa): `--final` witharai, nathnam `--retune` (log wenawa).

Aluth files: `experiments\tuneAll.py`, `engine\config.py` (frozen config eken engine eka hadanawa), `tests\testTuning.py`,
`docs\tuningWeeks13to14.md`, `docs\tuningResultsDummy\` (mage run eke outputs, thesis ekata reference).
Update: `engine\ccn.py` (`textMode="tfidf"` = ablation A1), `experiments\evaluate.py` (`checkNotFrozen`),
`baselines\b1-b4` (`--retune` guard), `b3`/`b4 --final` frozen n-gram range, radius, window kiyawanawa.

## Search protocol (Section 3.7.4 / 3.9.1, Table 3.4)

- **Same budget**: hama method ekakatama trials 2000 ma uparimaya (`--budget`). Trial = parameter setting ekak;
  threshold eka hama trial ekakadima 0.01-0.99 (step 0.01) sweep wenawa (B3: W eke min-max athara points 99).
  Grid eka 2000 ta wada podi nam okkoma, loku nam grid eken random 2000 (seed 42, reference setting eka hamawitama athule).
- **Objective**: stage 1 = binary val F1 (hama method ekatama ekama), stage 2 = auto F1 (deferral <= beta 20%),
  stage 3 = stream eke B-cubed F1.
- **Tie**: F1 samana nam Table 3.4 initial values walata langama setting eka, eeta passe wadi threshold eka.
- Train split: IDF / EM witharai (kalin widihatama). Frozen setting eka train eketh score kala (over-fit check, choose karanna use kale naha).
- Vectorised S eka hama method ekakatama `engine.compare()` ekka pair by pair check kala: max diff 2e-16.

| Method | Tuned parameters | Grid | Trials |
|---|---|---|---|
| B1 | D 10-500 m, T 0.5-14 d | 1,400 | 1,400 (full) |
| B2 | char n-gram range (14), threshold | 14 | 14 (full) |
| B3 | n-gram range (14), EM on train, W threshold | 14 | 14 (full) |
| B4 | weights T,G,M step 0.05; R {10,25,50,100} m (Appendix D); W {3,5,7,10,14} d; threshold | 4,620 | 2,000 |
| P, A1, A3 | w step 0.05; sigma_site {3,5,10}/{10,20,30}/{30,50,75}; kappa {2,3,4}; lambda {3,5,7,10,14}; rho {0.25,0.5,0.75} | 207,765 | 2,000 |
| A2 | sigma_site wenuwata fixed sigma {10,25,50,100} | 30,780 | 2,000 |
| A4 | gates naha, so kappa, rho naha | 23,085 | 2,000 |
| P..A4 stage 2 | E_min {0.4,0.5,0.6}, theta_low/high 0.01 grid | | |
| P stage 3 | phi {0.3,0.5,0.7} | | |

Fixed by design (sensitivity witharai): a_0 = 30 m, beta = 20%. **w_C = 0.15 fixed**: dummy eke C hama pair ekatama missing,
e nisa w_C data eken thoranna bae (renormalise karama eka E witharai wenas karanne). Real data eke C thiyenawa nam
script eka automatically 4-weight grid eka (1,771) use karanawa.

## Results (dummy data, seed 42 split, val 165 pairs, 69 duplicates)

```
Stage 1 (binary F1 on val):
  B1  val F1 0.979 (P 0.958, R 1.000); 1400 of 1400 settings (full); train F1 0.981
  B2  val F1 0.595 (P 0.431, R 0.957); 14 of 14 settings (full); train F1 0.560
  B3  val F1 0.914 (P 0.901, R 0.928); 14 of 14 settings (full); train F1 0.907
  B4  val F1 0.979 (P 0.958, R 1.000); 2000 of 4620 settings (random); train F1 0.957
  P   val F1 0.986 (P 0.972, R 1.000); 2000 of 207765 settings (random); train F1 0.981
  A1  val F1 0.986 ... train F1 0.954     A2  val F1 0.986 ... train F1 0.964
  A3  val F1 0.986 ... train F1 0.981     A4  val F1 0.979 ... train F1 0.964
Stage 2 (three-way, deferral <= 20%):
  P   E_min 0.5, theta 0.25 / 0.38: deferred 5 (3.0%), auto P 1.000 R 1.000 F1 1.000
  A1  E_min 0.5, theta 0.18 / 0.18: deferred 0 (0.0%), auto F1 0.986
  A2  E_min 0.5, theta 0.34 / 0.37: deferred 6 (3.6%), auto F1 1.000
  A4  (score band only)  0.22 / 0.39: deferred 12 (7.3%), auto F1 1.000
Stage 3: phi 0.3 / 0.5 / 0.7 -> B-cubed P 0.989 R 0.960 F1 0.975 (68 clusters, true 65) -> phi 0.5 (tie)
Sensitivity: P full grid (207,765, unequal budget) best F1 0.986 = 2000-trial budget eke F1 ekama (1,332 settings tie)
```

Frozen P (G-MSTEF): w = T 0.05, G 0.75, M 0.05, C 0.15 ; sigma_site 5 / 30 / 30 m ; kappa 3 ; lambda 7 d ; rho 0.5 ;
binary S >= 0.25 ; E_min 0.5 ; theta_low 0.25, theta_high 0.38 ; phi 0.5.
Okkoma values: `config\frozenParams.json`; Appendix D (Table D.1) rows: `experiments\results\tuning\parameterRegister.csv`
(commitId column eka commit karata passe purawanna).

Kalin (untuned) values ekka: P initial weights binary F1 0.958 -> 0.986; P-f auto F1 0.970 -> 1.000;
stream B-cubed F1 0.955 -> 0.975; B2 0.496 -> 0.595; B3 0.897 -> 0.914; B1 saha B4 0.979 (wenas naha).

## Thesis note (wadagath)

- **Dummy data eken tuning eka "distance witharai athi" kiyala kiyanawa.** P eka w_G 0.75, w_T 0.05 ta giya; B1/B4 th
  distance witharai. Dummy val eke duplicates okkoma 86 m athule, negatives godak 100 m ta wada durin (min 63 m) nisa. Meka dummy eke artefact ekak,
  G-MSTEF design eke problem ekak nemei. Real labelled data aawama `python experiments\tuneAll.py --force` ekak witharai
  (hama ekakma eka command eken). **Dummy eke frozen values thesis eke final numbers widihata use karanna epa.**
- Ablations A1-A4 dummy val eke P ta samanai (F1 0.986 / 0.979): 165 pairs walin H1-H5 wenas karanna bae. Real data ona.
  A3 = P (dummy eke status column naha). A5 ta parameters naha (P eke frozen values, clusters naha).
- **B2 eke frozen setting eka trivial**: threshold 0.01 = athwa hama pair ekama duplicate. Val eke "okkoma duplicate"
  F1 floor eka 0.590, B2 0.595 eeta podi wadi witharai (negatives 88-97% duplicate kiyala predict wenawa).
  Kalin threshold 0.14 eke dup_cross_lang 0% hoyagaththe: text-only eken cross-lingual pairs hoyanna bae.
  Thesis eke meka honestly kiyanna, nathnam B2 ta precision floor ekak (e.g. P >= 0.5) dala aye tune karanna puluwan.
- Val eke P vs B4 wenasa FP 1 (P00214) witharai: statistically meaningless, bootstrap CI test eke pennaida balanna.
- a_0 sensitivity: frozen threshold eke a_0 10 m -> F1 0.896, 50 m -> 0.952 (30 m -> 0.986). Threshold eka a_0 ta sensitive:
  real data eke accuracy column thiyenawa nam meka adu wenawa.
- beta 5%-30% okkoma ekama theta (deferral 3%), e nisa dummy eke budget eka bind wenne naha.
- Proposal eke B1 = "exact normalised text match", code eke B1 = distance + days (step 1). Thesis table eka ekata galapanna.
- Split eka 70/15/15 (step 1 seed 42). Proposal eka 60/20/20 kiyanawa; sealed test eka wenas wena nisa re-split kale naha.

## Ilaga step (Weeks 15-16, passe 17-18)

Prototype integrate karanna: `engine.config.buildEngine(cfg["methods"]["P"], lexicon, trainReports)`.
Final test run (17-18): baselines `--final`; G-MSTEF final script eka frozen config eka kiyawala test eka eka parak run karanna.

# DengueFusion: Weeks 17-18 = final test run (sealed test eka EKA PARAK, frozen values witharai)

Zip eka `C:\denguefusion` ekata extract karanna (tuning zip eka thiyena repo ekata). Aluth files 3 i:
`experiments\finalTest.py`, `tests\testFinalTest.py`, `docs\finalTestWeeks17to18.md`. Kalin file ekakwath wenas kale naha.

## Run karanna (PowerShell)

```
cd C:\denguefusion
Expand-Archive -Path $HOME\Downloads\denguefusion_finaltest.zip -DestinationPath C:\denguefusion -Force
venv\Scripts\activate
python -m unittest discover -s tests -p "test*.py" -v
python experiments\finalTest.py
```

Run eka thathpara 3-5 i. Outputs okkoma `experiments\results\final\` eke. Thesis ekata kelinma ganna puluwan
`summary.md` eka (tables markdown widihata).

**Baseline scripts `--final` wenama run karanna epa**: `finalTest.py` eka B1-B4 okkomatama ekama widihata run karanawa
(ewa run kalot test eka thawa parak unseal wenawa, log eke penawa).

## Script eka karana de

1. **Guards** (eka ekak hari fail unoth nawathinawa):
   - `config\frozenParams.json` thiyenna ona, `tunedOn = val`, `testSplitRead = false`.
   - `test.csv` eke SHA-256 = split manifest eke hash = frozenParams eke hash.
   - Kalin final run ekak (`experiments\results\final\finalRunManifest.json`) thiyenawa nam **refuse**.
     Crash ekak wage dekata witharai: `python experiments\finalTest.py --rerun "hethuwa"` (`rerunLog.txt` eke log wenawa).
     frozenParams.json wenas karala rerun karanna bae (refuse karanawa: eka test eka dekapara balanawa wage).
2. **Parameters**: `frozenParams.json` eken witharai. train split eka use karanne IDF (CCN, TF-IDF) saha B3 EM ta
   witharai (tuning eke widihatama). B3 EM eka deterministic: match share eka frozen value ekata samanada kiyala check karanawa.
3. **9 pairwise methods**: B1, B2, B3, B4, P, A1, A2, A3, A4 - binary mode (frozen threshold eka) -> P, R, F1, Accuracy,
   TP/FP/FN/TN, ms per pair. Hama ekakma `evaluate.py` haraha (`resultsLog.csv` eke `FINAL` rows).
4. **Three-way** (P, A1-A4): frozen theta_low / theta_high / E_min -> deferral rate, auto precision / recall / F1.
5. **Clusters (module g, A5)** test stream eke:
   - P stream, blocking on (main result) ; P stream, blocking off ; P stream, oracle PHI (deferred ewa hariyata resolve)
   - A5 = P pairwise decisions witharai (Duplicate pairs walin connected components, cluster / blocking naha)
   - B-cubed P/R/F1, clusters, inspections avoided (reports - clusters), wrong merges, comparisons per report,
     ms per report (mean, 95th percentile), blocking recall.
6. **Statistics** (Section 3.9.3): P vs anith hama method ekakma:
   - F1 difference + 95% paired bootstrap CI (1000 resamples, seed 42) - pair-level (proposal eke widihata)
     saha incident-level (incident eka mulinma resample: test eke pairs ekama incident eke nisa independent nemei).
   - McNemar exact test (discordant pairs: b = P hari / anika waradi, c = P waradi / anika hari).
7. **Hypotheses H1-H5** (`hypotheses.csv`): "supported" = pair-level CI eka 0 ta udin (Section 3.3 rule eka).
   - H1: CCN-only ta frozen threshold ekak naha (tune kale naha), e nisa cross-language pairs wala
     **average precision** (threshold naha) CCN T vs B2. Test eke kisima deyak tune karanne naha. P vs A1 th dala thiyenawa.
   - H2: P vs A2; low-accuracy subset (accuracy > 20 m) data eke accuracy column thiyenawa nam witharai.
   - H3: recurrence pairs (status / closed_at) thiyenawa nam witharai, nathnam "not testable".
   - H4: P vs B4 SAHA P vs B3 dekema CI 0 ta udin nam witharai supported.
   - H5: precision-deferral curve (`precisionDeferral.csv`): hama deferral level ekakatama theta grid eke hoda auto F1
     (saha eke precision), P vs A4. Meka **descriptive curve ekak** (proposal eke "varying theta_low, theta_high, E_min"),
     kisima value ekak choose karanna use karanne naha. Headline numbers = frozen points (`threeWayResults.csv`).
8. **Subgroups**: `byPairType.csv`, `byLanguagePair.csv` (hama method ekakma).
9. **Error analysis**: `errorsP.csv` = P eke hama FP / FN ekakma, T/G/M/C, gates, distance, days, anith methods hari da,
   descriptions dekama. **`causeCategory` column eka oya athin purawanna** (e.g. "same landmark, different container",
   "GPS near but different site", "lexicon gap", "time gap"). Thesis eke Section 3.9.3 eka meken.

## Mage sandbox run eka (dummy data, seed 42 split, test 165 pairs, 61 duplicates)

Oyage run eketh me numbers ma enna ona (code, data, seed ekai). Wenas nam kiyanna.

```
Binary:      B1 F1 0.952 | B2 0.521 | B3 0.913 | B4 0.928 | P 0.938 | A1 0.923 | A2 0.903 | A3 0.938 | A4 0.923
Val -> test: P 0.986 -> 0.938, B1 0.979 -> 0.952, B4 0.979 -> 0.928
Three-way:   P defer 5.5%, auto F1 0.946 ; A4 defer 7.9%, auto F1 0.944
Clusters:    P stream B-cubed F1 0.929 (71 clusters, true 65), 2.5 comparisons/report (no blocking: 67)
             oracle PHI 0.964 ; A5 pairwise 0.884 ; blocking recall 1.000
P vs B4 dF1 +0.009 [-0.024, +0.049]   P vs B3 +0.024 [-0.026, +0.075]   P vs B1 -0.015 [-0.053, +0.019]
P vs A2 +0.034 [+0.007, +0.072] (incident-level [0.000, +0.067])   P vs A3 0 (identical)
H1 CCN AP 0.705 vs B2 0.332 (cross-language) ; H2 pair-level supported ; H3 not testable ; H4 not supported ; H5 P >= A4
```

## Thesis note (wadagath)

- **Meka dummy data.** Final thesis numbers real labelled data walin ona: `tuneAll.py --force` passe
  `finalTest.py` (aluth split ekak nam aluth `finalRunManifest` ekak; parana `experiments\results\final\` folder eka
  `final_dummy` widihata rename karala thiyaganna, nathnam script eka refuse karanawa).
- Dummy test eke **H4 support wenne naha**: P (0.938) B4 (0.928) ta podi wadi, B1 (0.952) ta wada adui. Hethuwa tuning
  note eke kiwwa artefact ekama: dummy eke distance eka witharak athi, e nisa B1 hodama. Meka honestly report karanna
  (results selectively report karanna epa, Section ethics). 165 pairs / 20 incidents walin CI loku.
- Val -> test F1 drop eka (P 0.986 -> 0.938) val eka podi (165 pairs) nisa threshold over-fit ekak. Thesis eke limitation ekak.
- A3 = P hariyatama (dummy eke status naha), A1 / A4 test eke P ta wada podi adui, A2 eka pair-level CI eken witharai.
- A5: clusters (anti-chaining + medoid) B-cubed F1 0.929 vs pairwise 0.884, blocking eken comparisons 67 -> 2.5,
  recall nathi wenne naha (1.000). Meka RQ4 / A5 result eka.
- Ms timings oyage laptop eke enawa (mage ewa Linux sandbox eke).

## Ilaga step

Roadmap eke Weeks 15-16 (prototype integrate) thawama naha: `engine.config.buildEngine(cfg["methods"]["P"], ...)`
eken prototype eka hadanna puluwan. Passe: error analysis (`errorsP.csv` causeCategory) saha Chapter 4/5 write-up.

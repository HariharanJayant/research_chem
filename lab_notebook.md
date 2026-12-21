# Lab Notebook: Ammonia Flame NO Mechanism Study

Rules:
- Add an entry every work session. Newest entry at the bottom.
- Each entry: date, who, what you did, the exact command or file, the result, problems, next step.
- Never delete old entries. If something was wrong, add a new entry saying so.
- Note any AI help (what you asked, what it produced, how you checked it).

---

## 2026-11-24 (Tue)
**Who:** [Hari Jayant]

**Goal:** Test the batch runner before using it on ammonia.

**Done:**
- Installed Python and Cantera.
- Ran the batch runner on methane/air flames using GRI-Mech 3.0 (test case only, not project data).
- Command:
  `python batch_runner.py --mech gri30.yaml --fuel CH4:1 --phi 0.7 1.4 8 --pressure 1 --temp 300 --out results_gri30.csv`
- Set up a private GitHub repository and pushed `batch_runner.py` and `results_gri30.csv`.

**Results:**
- 8 of 8 cases converged; ran on 19 parallel workers.
- Flame speed 38.09 cm/s at phi = 1.0, peak near phi = 1.05 to 1.1.
- Matches the reference run exactly, so the pipeline works.

**AI use:** `batch_runner.py` was written by Claude (Anthropic) and tested before handoff. Verified by checking our results against the reference run and Cantera's published example (about 38 cm/s at phi = 1.0).

**Problems:** None.

**Next:**
- Get the research plan signed (no ammonia runs before that).
- Get the Mei 2020 mechanism file and run the first NH3/air flames (expect under about 7 cm/s at phi = 1.0).

---

## 2026-11-24 (Tue), second session
**Who:** [Hari Jayant]

**Goal:** Build and test the NO sensitivity ("nudge test") script before using it on ammonia.

**Done:**
- Added `nudge_test.py`. For one flame it speeds up each reaction by 5%, re-solves, and measures NO 1 cm past the flame front. Normalized sensitivity: S_NO = (change in NO / baseline NO) / 0.05. Flame-speed sensitivities for all reactions come from Cantera's adjoint method.
- First run failed on Python 3.14 ("badly formed help string": a bare % sign in a help message). Fixed by changing % to %%.
- Test case (methane, not project data):
  `python nudge_test.py --mech gri30.yaml --fuel CH4:1 --phi 1.0 --pressure 1 --temp 300`

**Results:**
- Baseline: Su = 38.093 cm/s, NO(1 cm) = 81.00 ppm, 325 reactions.
- All 325 reactions nudged on 19 workers in 34 s, 0 failed.
- Top 5 for NO:
  - +0.553  N + NO <=> N2 + O
  - -0.379  H + O2 <=> O + OH
  - +0.205  CH + N2 <=> HCN + N
  - +0.138  NNH + O <=> NH + NO
  - +0.127  CH3 + H (+M) <=> CH4 (+M)
- Output files: `nudge_gri30_CH41_phi1.0_P1.0.csv` and `.png`.

**Checks:**
- Nudging H + O2 <=> O + OH by +5%, -5% and +1% gave -0.379, -0.411 and -0.382, and re-solving with no nudge gave exactly the baseline NO. So the sensitivities are real, not numerical noise.
- The top reactions make chemical sense: N + NO <=> N2 + O is the key step of thermal (Zeldovich) NO, and CH + N2 <=> HCN + N starts prompt (Fenimore) NO, the two textbook NO routes in methane flames.

**AI use:** `nudge_test.py` was written by Claude (Anthropic); the Python 3.14 bug was fixed by Claude after we reported the error. Checked as described above.

**Next:**
- Signed research plan and Mei 2020 mechanism file from [ChemE friend's name].
- Then run `batch_runner.py` and `nudge_test.py` on NH3/air.

---

## 2026-11-24 (Tue), third session
**Who:** [Hari Jayant]

**Goal:** Collect ammonia mechanisms and convert them to Cantera format. (Files only; no ammonia flames run, since the research plan is not yet signed.)

**Done:**
- Drafted the research plan with Claude: rationale, hypothesis, procedures, risk and safety, data analysis, roles, bibliography. Sent to [ChemE friend's name] to review before the sponsor signs.
- Downloaded 6 ammonia mechanisms from the open CollectionOfMechanisms repository on GitHub (MIT license): Glarborg 2018, Nakamura 2017, Shrestha 2021, Stagni 2023, CRECK-NH3 2025, Alzueta 2023.
- Added `convert_mechs.py`, which converts each mechanism's CHEMKIN files to Cantera YAML and checks that it loads.
- Command: `python convert_mechs.py`

**Results (`mechanism_check.csv`):** all 6 OK, all contain NH3, NO and H2, all include transport data.

| Mechanism | Species | Reactions |
| --- | --- | --- |
| Glarborg 2018 | 151 | 1394 |
| Shrestha 2021 | 125 | 1099 |
| Alzueta 2023 | 42 | 281 |
| Nakamura 2017 | 38 | 232 |
| CRECK-NH3 2025 | 34 | 273 |
| Stagni 2023 | 31 | 203 |

**Problems and fixes:**
- Glarborg's thermo file began with a hidden byte-order-mark character, and its reaction file had an empty THERMO block, both of which stopped the converter. Removed them; originals kept as `.orig` files.
- Glarborg wrote two pressure-dependent rates as duplicate reactions with negative rate values, which Cantera 3 rejects. The script merges each group into one reaction (Cantera sums the terms), so the math is unchanged. Checked: the merged rate for C2H3 + CH2O <=> C2H4 + HCO equals the hand-calculated sum at 1000 K and 1800 K. Glarborg therefore has 1394 reactions instead of the original 1397.
- On Windows the script first failed with a UnicodeEncodeError when saving Glarborg; fixed by saving as UTF-8.
- "Discontinuity at Tmid = 1000" warnings for HOCHO and OHV are small mismatches in thermo fits, common and harmless.

**AI use:** Research plan draft, mechanism search and `convert_mechs.py` by Claude (Anthropic). Checked by loading every mechanism and verifying the merged Glarborg rates by hand.

**Next:**
- Research plan reviewed and signed.
- Download Mei 2019 (base mechanism) from CERFACS and the other da Rocha 2019 mechanisms from supplementary materials.
- First NH3/air runs after the signature.

---

## 2026-11-25 (Wed)
**Who:** [Jesus Salaazar]

**Goal:** Build the experimental dataset the mechanisms will be validated against. (Literature data only; no simulations run, since the research plan is not yet signed.)

**Done:**
- Found the ChemKED database (github.com/pr-omethe-us/ChemKED-database, CC BY 4.0). Its `ammonia` folder holds published ammonia measurements in machine-readable form, curated by the ELTE Chemical Kinetics Laboratory (ReSpecTh), each with the DOI of the original paper. This replaces digitizing points off figures by hand.
- Added `extract_flame_data.py`, which pulls every laminar flame speed measurement into one CSV.
- Command: `python extract_flame_data.py downloads/ChemKED-database/ammonia`

**Results:**
- `experimental_flame_speeds.csv`: 1504 measurements from 17 papers (NH3, NH3/H2, NH3/CO; 0.5 to 10 atm; 298 to 476 K). 47 duplicate rows removed (the same point listed in two series of one paper).
- `validation_targets_inscope.csv`: 296 points that match our conditions (NH3/H2 in air, about 298 K) from 10 papers. Plot: `validation_targets_inscope.png`.
- NH3/air, phi = 1.0, 1 atm, 298 K: 8 labs measured 6.10 to 7.00 cm/s (mean 6.54). So the experiments themselves agree to about plus or minus 0.5 cm/s, which sets how close a mechanism needs to be to count as "agreeing."
- Coverage at the conditions in the plan:

| H2 in fuel | 1 atm | 3 atm | 5 atm |
| --- | --- | --- | --- |
| 0% | 28 points, 8 papers | 6 points | 6 points |
| 30% | 12 points, 3 papers | none | none |
| 40% | 47 points, 5 papers | 14 points | 19 points |

**Checks:**
- Equivalence ratio recomputed from each mixture's composition (NH3 + 0.75 O2, H2 + 0.5 O2, CO + 0.5 O2) matched the reported value for every one of the 1504 points (all within 0.02). This confirms the compositions were read correctly.

**Decision needed:** No one has measured 30% H2 at 5 atm, so the plan's 30% H2 blend cannot be validated at high pressure. 40% H2 has data at 1, 3 and 5 atm from three groups. Proposal: change the blend in the research plan from 30% to 40% H2 before it is signed.

**Mechanism note:** Mei 2019 is still not in hand. The CERFACS page lists a YAML file but no working link was found, and the journal's supplementary files are behind a paywall. Try downloading it in a browser or through the school library, or email the corresponding author.

**AI use:** Claude (Anthropic) found the database, wrote `extract_flame_data.py`, and ran it. Checked by the equivalence-ratio cross-check above and by comparing the phi = 1 NH3/air values against the 6 to 7 cm/s range reported in the literature.

**Next:**
- Decide 30% vs 40% H2, update the plan, get it signed.
- Get the Mei 2019 file.
- After signing: run all mechanisms at the validation conditions and compare.

---

## 2026-11-25 (Wed), second session
**Who:** [Hari Jayant]

**Research plan signed:** [date] by [teacher's name]. (All runs below were made after this date.)

**Goal:** First ammonia simulations: quick check, then the main run (every mechanism at every condition), then NO nudge tests for every mechanism.

**Conditions (final):** pure NH3 and 60% NH3 / 40% H2 (by mole) in air; phi 0.8 to 1.4 in steps of 0.05; 1 and 5 atm; 298 K. 40% H2 chosen instead of 30% because experimental flame speeds exist for 40% at 1 and 5 atm but not for 30% at 5 atm.

**Test 0 (quick check):**
`python batch_runner.py --mech mechs/Stagni-2023/Stagni-2023.yaml --fuel NH3:1 --phi 0.9 1.1 3 --pressure 1 --temp 298 --out test0_nh3.csv`
- 3 of 3 converged in about 2 s each. Su = 6.16, 7.46, 9.02 cm/s at phi = 0.9, 1.0, 1.1. Measured at phi = 1.0: 6.1 to 7.0 cm/s (8 labs). Pipeline works on ammonia.

**Main run:**
`python batch_runner.py --mech mechs/Glarborg/Glarborg.yaml mechs/Nakamura/Nakamura.yaml mechs/Shrestha/Shrestha.yaml mechs/Stagni-2023/Stagni-2023.yaml mechs/CRECK-NH3/CRECK-NH3.yaml mechs/Alzueta-2023/Alzueta-2023.yaml --fuel NH3:1 NH3:0.6,H2:0.4 --phi 0.8 1.4 13 --pressure 1 5 --temp 298 --out results_main.csv`
- 307 of 312 flames converged.
- 5 failed, all Shrestha, 40% H2, 5 atm, rich (phi = 1.10, 1.25, 1.30, 1.35, 1.40), each after 34 to 49 minutes ("Could not find a solution for the 1D problem"). Logged in `results_main_failures.log`.
- Typical time per flame: under 15 s for the four small mechanisms; 4 to 7 min for Glarborg; 2 to 14 min for Shrestha at 1 atm, about 35 min at 5 atm with H2.

**Flame speed vs experiments** (`fig1_flame_speed_vs_experiments.png`, `flame_speed_error_summary.csv`; mean absolute error against measured points):

| Mechanism | NH3, 1 atm | NH3, 5 atm | 40% H2, 1 atm | 40% H2, 5 atm |
| --- | --- | --- | --- | --- |
| CRECK-NH3 | 1.5 cm/s | 0.4 | 1.4 | 0.3 |
| Shrestha | 1.0 | 0.8 | 2.0 | 0.8 (12 of 15 points) |
| Stagni-2023 | 1.7 | 0.8 | 3.5 | 3.5 |
| Nakamura | 1.6 | 1.4 | 3.0 | 4.5 |
| Alzueta-2023 | 4.1 | 2.1 | 4.8 | 3.7 |
| Glarborg | 5.5 | 3.3 | 8.9 | 6.8 |

- CRECK-NH3 and Shrestha match the experiments best. Glarborg and Alzueta-2023 predict flames that are too fast everywhere (Glarborg 11.7 cm/s at phi = 1.0, 1 atm, vs 6.1 to 7.0 measured).
- All mechanisms over-predict the leanest pure-NH3 points (measured 2.1 cm/s at phi = 0.8).

**NO disagreement** (`fig2_NO_spread.png`, `NO_spread_summary.csv`; NO 1 cm past the flame front):
- Lean and stoichiometric (phi 0.8 to 1.0): the highest prediction is about 2 times the lowest at every pressure and fuel. Example, pure NH3, phi = 1.0, 1 atm: 2466 ppm (Shrestha) to 5286 ppm (Glarborg).
- Ordering is the same almost everywhere on the lean side: Glarborg > Alzueta > CRECK > Nakamura ≈ Stagni > Shrestha. Shrestha is the low outlier by a wide margin.
- Rich side (phi 1.1 to 1.4): NO falls to tens or hundreds of ppm. The ratio between mechanisms reaches 9 to 15, mainly because the predicted rich drop-off happens at slightly different phi in each mechanism.

**Nudge tests** (pure NH3, phi = 1.0, 1 atm, 298 K, +5% per reaction), e.g.:
`python nudge_test.py --mech mechs/Stagni-2023/Stagni-2023.yaml --fuel NH3:1 --phi 1.0 --pressure 1 --temp 298`
- All 6 mechanisms finished with 0 failed reactions (281, 273, 1394, 232, 1099, 203 reactions).
- Output: `nudge_<mechanism>_NH31_phi1.0_P1.0.csv` and `.png` for each.
- The same small set of reactions tops every mechanism's list:
  - NH + OH <=> H + HNO (raises NO, +0.20 to +0.37)
  - NH + NO <=> H + N2O (lowers NO, -0.19 to -0.31)
  - N + NO <=> N2 + O (lowers NO, about -0.2; Nakamura writes it backwards as N2 + O <=> N + NO, same reaction)
  - H + O2 <=> O + OH (raises NO, +0.23 to +0.30)
  - N + OH <=> H + NO (raises NO, +0.10 to +0.16)
  - NH2 + NO <=> H2O + N2 (lowers NO, about -0.1)
- Only 11 to 16 reactions per mechanism have |S_NO| above 0.05, out of 200 to 1400. This is a first sign the hypothesis (5 or fewer reactions explain most of the disagreement) is plausible.
- Nakamura lists NH2 + NO <=> H2O + N2 as two duplicate entries (S = -0.20 and +0.12); they must be added together (net about -0.09) when comparing with other mechanisms.

**Rate constants of the top reactions at 1800 K** (`rate_constants_1800K_top_reactions.csv`): biggest differences between mechanisms are in NH2 + O <=> H + HNO (factor 5.9), NH + NH2 <=> H + N2H2 (3.2), NH2 + NO <=> NNH + OH (2.3), NH + NO <=> N2 + OH (2.2) and NH + NO <=> H + N2O (1.9). Shrestha has the highest values of NH2 + NO <=> NNH + OH and NH + NO <=> H + N2O, both of which remove NO. These are the first candidates for the swap tests. (Alzueta names N2H2 as tHNNH/cHNNH, so that reaction was not matched there.)

**Checks:**
- The pipeline was re-tested on ammonia: a flame marked as failed was re-solved by continuation (see below) and matched the original result to 0.03% in flame speed and 0.04% in NO.
- Flame speeds were compared against 296 independent measurements from 10 papers (previous entry).

**Problems:**
- 5 Shrestha failures at 5 atm with H2 (above). Added `retry_failed.py`, which starts from the nearest converged phi and steps toward the failed one, re-using each solution as the next starting guess. Not yet run on the 5 cases.
- `nudge_gri30_CH41_phi1.0_P1.0.csv` re-uploaded with this batch is the old methane test from 2026-11-24, not new data.

**AI use:** Claude (Anthropic) wrote `retry_failed.py` and the analysis code, made `fig1` and `fig2`, computed the error, NO-spread and rate-constant tables, and drafted this entry. The simulations were run by [name] on the team's PC. Checked as described under Checks. The chemical explanation of why these reactions matter is still to be written by [ChemE friend's name].

**Next:**
- Run `python retry_failed.py --results results_main.csv` for the 5 Shrestha failures.
- Repeat nudge tests at phi = 1.4 and at 5 atm, and for the 40% H2 fuel.
- [ChemE friend's name]: write the chemical interpretation of the top reactions (which species, NO made or destroyed, why Shrestha predicts less NO).
- Pick swap-test reactions from the nudge results and the rate-constant table.

---

## 2026-11-28 (Sat)
**Who:** [Hari Jayant]

**Goal:** Fix the failed Shrestha flames, then repeat the NO nudge test at three more conditions for all 6 mechanisms.

**Retry of failed flames:**
`python retry_failed.py --results results_main.csv`
- Fixed 2 of 5: Shrestha, 40% H2, 5 atm, phi = 1.10 (Su = 15.47 cm/s, NO = 1049 ppm) and phi = 1.25 (Su = 14.56 cm/s, NO = 95 ppm).
- phi = 1.30, 1.35, 1.40 still failed after stepping from phi = 1.25 in steps of 0.025. Stopped there (each attempt takes 30+ minutes). These 3 points are left out of the results; 309 of 312 flames are now complete.

**Nudge tests (18 new runs, 0 failed reactions in any run):**
- `for %m in (Stagni-2023 CRECK-NH3 Nakamura Alzueta-2023 Shrestha Glarborg) do python nudge_test.py --mech mechs/%m/%m.yaml --fuel NH3:1 --phi 1.4 --pressure 1 --temp 298`
- same with `--phi 1.0 --pressure 5`
- same with `--fuel NH3:0.6,H2:0.4 --phi 1.0 --pressure 1`
- With the 6 from 2026-11-25 there are now 24 nudge tests: 6 mechanisms x 4 conditions.

**Comparison** (`compare_nudges.py`, `nudge_comparison.png`, `nudge_comparison_<condition>.csv`): the script lines up the same reaction across mechanisms even when it is written differently (reversed, different third-body label, duplicate entries added together, Alzueta's tHNNH/cHNNH counted as N2H2).

**Results:**
- Only 18 to 27 reactions matter (|S_NO| > 0.05 in at least one mechanism) at each condition, out of 200 to 1400 per mechanism.
- phi = 1.0, 5 atm: almost the same list and order as 1 atm. NH + OH <=> H + HNO, H + O2 <=> O + OH, NH + NO <=> H + N2O and N + NO <=> N2 + O are the top four in every mechanism.
- 40% H2: H + O2 <=> O + OH becomes the top reaction in all six (+0.34 to +0.39). NH + OH <=> H + HNO drops to +0.10 to +0.25.
- phi = 1.4 (rich): the picture changes completely. NO is only 6 to 18 ppm. The biggest effects are NH + OH <=> H + HNO (+0.59 to +0.78) and the two NH2 + NO reactions, which remove NO (NH2 + NO <=> NNH + OH: -0.41 to -0.60; NH2 + NO <=> H2O + N2: -0.16 to -0.53). H + O2 <=> O + OH flips to lowering NO in 5 of 6 mechanisms.
- Where the mechanisms disagree most on how much a reaction matters (the "spread" column):
  - rich: NH2 + NO <=> H2O + N2 (Shrestha -0.16 vs Glarborg -0.53), NH + NH2 <=> H + N2H2 (+0.05 to -0.29), 2 NH2 <=> H2 + N2H2 (+0.08 to -0.26), NH3 <=> H + NH2 (+0.13 to +0.40)
  - lean/stoichiometric: NH + OH <=> H + HNO (+0.20 to +0.42), NH2 + O <=> H + HNO (Shrestha +0.02 to +0.03 vs others +0.07 to +0.13)
- Shrestha stands out at phi = 1.0: NNH <=> H + N2 (+0.08 to +0.11) and NNH + O2 <=> HO2 + N2 (-0.08 to -0.10) matter only in Shrestha; in the other five they are near zero. CRECK is the only mechanism with NH + OH <=> H2 + NO.

**Checks:** 0 failed reactions in all 18 runs. Baseline Su and NO in each nudge file match `results_main.csv` for the same mechanism and condition.

**AI use:** Claude (Anthropic) wrote `compare_nudges.py`, made `nudge_comparison.png` and the comparison tables, and drafted this entry. Runs by [name]. The chemical explanation of these results is to be written by [ChemE friend's name].

**Next:**
- [Jesus Salazar]: write the chemical interpretation (see the questions list), including why the NNH reactions matter only in Shrestha, and why the important reactions change in rich flames.
- Pick 5 to 8 swap-test reactions using `nudge_comparison.png` (important) and `rate_constants_1800K_top_reactions.csv` (disagreement).

---

## 2026-12-21 (Mon)
**Who:** [MechE friend's name]

**Goal:** Swap tests. These test the hypothesis that five or fewer reactions explain at least 70% of the NO disagreement between mechanisms.

**Method:** `swap_test.py` takes a target mechanism (A) and a donor (B). It copies B's version of each listed reaction into A, one at a time and then all together, re-solves the flame, and reports the share of the NO gap closed: 100 x (NO_swapped - NO_A) / (NO_B - NO_A). It also swaps only the thermochemistry (B's thermo data for every species both share). All runs: pure NH3/air, phi = 1.0, 1 atm, 298 K, NO measured 1 cm past the flame front. Shrestha was the target because it predicts the lowest NO. Every modified mechanism is saved in `swap_mechs/` so any result can be checked.

**Check of the script:** rebuilding a mechanism through the script with nothing swapped reproduced the original flame exactly (Stagni-2023: Su 7.4587 cm/s, NO 3607.47 ppm in both cases; Nakamura: 7.3814 cm/s, 3688.61 ppm in both). Swaps of reactions that Stagni-2023 and Glarborg write with identical rates gave identical results in both pairs, as expected.

**Commands (one line each):**
- `python swap_test.py --target Shrestha --donor Stagni-2023 --fuel NH3:1 --phi 1.0 --pressure 1 --reaction-file swap_list.txt`
- same with `--donor Glarborg`
- `python swap_test.py --target Shrestha --donor Stagni-2023 --fuel NH3:1 --phi 1.0 --pressure 1 --reaction-file swap_list_top3.txt --name top3`
- same with `swap_list_top5.txt --name top5`
- `python swap_test.py --target Shrestha --donor Glarborg --fuel NH3:1 --phi 1.0 --pressure 1 --reaction-file swap_list_broad.txt --name broad` (24 reactions)

**Results, Shrestha (2466 ppm) vs Stagni-2023 (3607 ppm):**

| Swap | NO gap closed |
| --- | --- |
| NNH <=> H + N2 alone | 47% |
| NH + NO <=> H + N2O alone | 42% |
| NNH + O2 <=> HO2 + N2 alone | 32% |
| NH2 + O <=> H + HNO alone | 16% |
| NH2 + NO <=> NNH + OH alone | 9% |
| Top 3 together | 115% |
| Top 5 together | 143% |
| Thermochemistry only | 2% |

- **Hypothesis supported for this pair:** 3 reactions close more than 70% of the gap (115%; above 100% means they overshoot).
- The overshoot shows the swaps interact. With the top 3 swapped, the flame speed became 11.08 cm/s, faster than either original mechanism (6.79 and 7.46). The hybrid matches NO, but it is not a consistent mechanism.

**Results, Shrestha (2466 ppm) vs Glarborg (5286 ppm):**

| Swap | NO gap closed |
| --- | --- |
| NNH <=> H + N2 alone | 19% |
| NH + NO <=> H + N2O alone | 17% |
| NNH + O2 <=> HO2 + N2 alone | 13% |
| H + N2O <=> N2 + OH alone | 7% |
| The 7 reactions in `swap_list.txt` together | 49% |
| All 24 reactions in `swap_list_broad.txt` together | 74% |
| Thermochemistry only | 2% |
| All 24 + thermochemistry | 81% |

- **Hypothesis not supported for this pair:** about half the gap comes from the same three reactions, but reaching 70% takes 24 reactions. The rest is spread over many small differences. Glarborg also predicts a much faster flame (11.69 vs 6.79 cm/s).

**Main findings so far:**
1. The same three reactions are the top three in both pairs: NNH <=> H + N2, NH + NO <=> H + N2O and NNH + O2 <=> HO2 + N2.
2. The disagreement comes from reaction rates, not thermochemistry (2% in both pairs).
3. Shrestha's NNH chemistry is the outlier. Swapping in another mechanism's NNH <=> H + N2 alone raised Shrestha's flame speed from 6.79 to 9.75 cm/s and its NO by 539 ppm.

**AI use:** Claude (Anthropic) wrote `swap_test.py` and the three reaction lists, checked the script as described above, and drafted this entry. Runs by [MechE friend's name]. The starting reaction list came from the nudge tests and still needs to be justified by [ChemE 1] and [ChemE 2].

**Next:**
- ChemE 1 and ChemE 2: explain in their own words why NNH <=> H + N2 changes both NO and flame speed so much, and why NH + NO <=> H + N2O matters.
- Find which reactions make up the remaining Glarborg gap, and check the core H2/O2 chemistry, which may explain Glarborg's faster flame.
- Repeat the top-3 swap at 5 atm, with 40% H2, and at phi = 1.4, to see whether the same three reactions matter there too.

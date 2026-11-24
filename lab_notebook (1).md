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

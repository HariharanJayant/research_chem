# Lab Notebook: Ammonia Flame NO Mechanism Study

Rules:
- Add an entry every work session. Newest entry at the bottom.
- Each entry: date, who, what you did, the exact command or file, the result, problems, next step.
- Never delete old entries. If something was wrong, add a new entry saying so.
- Note any AI help (what you asked, what it produced, how you checked it).

---

## 2026-11-24 (Tue)
**Who:** [ECE friend's name]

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

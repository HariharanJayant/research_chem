"""
compare_nudges.py - lines up nudge-test results from every mechanism so the same
reaction can be compared side by side, even when mechanisms write it differently.

Matching rules (so one chemical reaction gets one row):
  - reactants and products are compared as sets, so A + B <=> C + D matches
    D + C <=> B + A (Nakamura writes N2 + O <=> N + NO, others N + NO <=> N2 + O)
  - third-body labels are ignored: (+M), (+H2O), + M ... are the same reaction
  - N2H2 isomers named tHNNH / cHNNH (Alzueta) are treated as N2H2
  - duplicate or collider-specific entries of one reaction are ADDED together
    (for small nudges the sensitivities add, so the sum is the whole reaction's effect)

Usage: python compare_nudges.py            (reads every nudge_*.csv in this folder)
Output: nudge_comparison_<condition>.csv and nudge_comparison.png
"""
import glob, os, re
import numpy as np, pandas as pd

MECHS = ["Stagni-2023", "Glarborg", "Alzueta-2023", "CRECK-NH3", "Nakamura", "Shrestha"]
CONDS = {"NH31_phi1.0_P1.0": "NH3, phi 1.0, 1 atm",
         "NH31_phi1.0_P5.0": "NH3, phi 1.0, 5 atm",
         "NH31_phi1.4_P1.0": "NH3, phi 1.4, 1 atm",
         "NH30.6_H20.4_phi1.0_P1.0": "60/40 NH3/H2, phi 1.0, 1 atm"}
RENAME = {"tHNNH": "N2H2", "cHNNH": "N2H2"}
LABEL = {}


def side(s):
    s = re.sub(r"\(\+[^)]*\)", "", s)
    out = []
    for t in s.split("+"):
        t = t.strip()
        if not t or t == "M":
            continue
        m = re.match(r"^(\d+)\s+(.*)$", t)
        n, sp = (int(m.group(1)), m.group(2)) if m else (1, t)
        out += [RENAME.get(sp, sp)] * n
    return tuple(sorted(out))


def key(eq):
    l, r = re.split(r"<=>|=>|<=", eq)
    a, b = side(l), side(r)
    return " + ".join(min(a, b)) + " <=> " + " + ".join(max(a, b))


def load(mech, cond):
    f = f"nudge_{mech}_{cond}.csv"
    if not os.path.exists(f):
        return None
    d = pd.read_csv(f, comment="#")
    d["key"] = d.reaction.map(key)
    for k, r in zip(d.key, d.reaction):  # readable label: first spelling seen
        LABEL.setdefault(k, re.sub(r"\s*\(\+[^)]*\)", "", r).replace(" + M", ""))
    return d.groupby("key").S_NO.sum()


import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
fig, axes = plt.subplots(2, 2, figsize=(18, 15), gridspec_kw={"wspace": 0.55, "hspace": 0.3})
for ax, (cond, label) in zip(axes.flat, CONDS.items()):
    cols = {m: load(m, cond) for m in MECHS}
    t = pd.DataFrame({m: s for m, s in cols.items() if s is not None})
    t["max_abs"] = t.abs().max(axis=1)
    t["spread"] = t[MECHS].max(axis=1) - t[MECHS].min(axis=1)
    t = t.sort_values("max_abs", ascending=False)
    t.index = [LABEL.get(k, k) for k in t.index]
    t.index.name = "reaction"
    t.round(4).to_csv(f"nudge_comparison_{cond}.csv")
    top = t.head(15)
    im = ax.imshow(top[MECHS].values, cmap="RdBu_r", vmin=-0.8, vmax=0.8, aspect="auto")
    ax.set_xticks(range(len(MECHS)), MECHS, rotation=30, ha="right")
    ax.set_yticks(range(len(top)), top.index, fontsize=8)
    for i in range(len(top)):
        for j, m in enumerate(MECHS):
            v = top[m].iloc[i]
            ax.text(j, i, "" if np.isnan(v) else f"{v:+.2f}", ha="center", va="center", fontsize=7)
    ax.set_title(label)
fig.colorbar(im, ax=axes, shrink=0.5, label="NO sensitivity (red = speeds up NO, blue = lowers NO)")
plt.savefig("nudge_comparison.png", dpi=120, bbox_inches="tight")
print("saved")

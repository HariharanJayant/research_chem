"""
swap_test.py - tests the hypothesis: do a few reactions (and/or thermochemistry)
explain most of the NO disagreement between two mechanisms?

For a pair of mechanisms, A (the one we change) and B (the donor):
  1. Solve the flame with A and with B -> NO_A, NO_B. The gap is NO_B - NO_A.
  2. For each reaction you list, replace A's version with B's version, re-solve,
     and report how much of the gap closed:
         gap closed (%) = 100 * (NO_swapped - NO_A) / (NO_B - NO_A)
  3. Swap ALL listed reactions together.
  4. Swap thermochemistry only: every species both mechanisms share gets B's
     thermo data (A's reactions and transport kept).
  5. Swap all listed reactions + thermo together.
100% means the swap fully explains the gap; 0% means it explains none of it.
Negative or >100% means the swap overshoots (interactions with other reactions).

Reactions are matched the same way as compare_nudges.py: written in either
direction, any third-body label, duplicate entries all swapped together.
If B's version uses a species A does not have, that swap is skipped and reported.

Each modified mechanism is saved in swap_mechs/ so any result can be re-checked.

Usage (one line):
  python swap_test.py --target Shrestha --donor Glarborg --fuel NH3:1 --phi 1.0
      --pressure 1 --reactions "NH2 + NO <=> NNH + OH" "NH + NO <=> H + N2O"

  Reactions can also be listed in a text file, one per line:
  python swap_test.py --target Shrestha --donor Glarborg --fuel NH3:1 --phi 1.0
      --pressure 1 --reaction-file swap_list.txt

Output: swap_<target>_from_<donor>_<condition>.csv and a bar chart .png
"""

import argparse
import csv
import os
import re
import time
from multiprocessing import Pool, cpu_count

import numpy as np

PROBE_M = 0.01  # NO measured 1 cm past the flame front, as in batch_runner.py
RENAME = {"tHNNH": "N2H2", "cHNNH": "N2H2"}
SI_UNITS = {"length": "m", "time": "s", "quantity": "kmol", "activation-energy": "J/kmol"}


# ---------- reaction matching (same rules as compare_nudges.py) ----------
def _side(s):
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
    left, right = re.split(r"<=>|=>|<=", eq)
    a, b = _side(left), _side(right)
    return " + ".join(min(a, b)) + " <=> " + " + ".join(max(a, b))


def plain(x):
    """Cantera's input_data holds its own map types; convert to plain Python for YAML."""
    if hasattr(x, "items"):
        return {str(k): plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [plain(v) for v in x]
    if isinstance(x, np.ndarray):
        return x.tolist()
    if isinstance(x, np.generic):
        return x.item()
    return x


def parse_fuel(text):
    return {k.strip(): float(v) for k, v in (p.split(":") for p in text.split(","))}


def mech_path(name):
    return os.path.join("mechs", name, f"{name}.yaml")


# ---------- building modified mechanisms ----------
def build_yaml(target, donor, swap_keys, swap_thermo, out_path):
    """Write A's mechanism with B's reactions for swap_keys and/or B's thermo.
    Returns (list of keys actually swapped, list of notes)."""
    import cantera as ct
    import yaml

    A = ct.Solution(mech_path(target))
    B = ct.Solution(mech_path(donor))
    a_species = set(A.species_names)
    notes, swapped = [], []

    # species: A's, optionally with B's thermo (A's transport kept)
    species = []
    for sp in A.species():
        d = plain(sp.input_data)
        if swap_thermo and sp.name in B.species_names:
            d["thermo"] = plain(B.species(sp.name).input_data["thermo"])
        species.append(d)

    # reactions: A's, with listed ones replaced by B's
    a_rxns = [A.reaction(i) for i in range(A.n_reactions)]
    b_rxns = [B.reaction(i) for i in range(B.n_reactions)]
    replace = {}
    for k in swap_keys:
        donors = [r for r in b_rxns if key(r.equation) == k]
        if not donors:
            notes.append(f"{k}: not in {donor}, skipped")
            continue
        missing = {s for r in donors for s in list(r.reactants) + list(r.products)} - a_species
        if missing:
            notes.append(f"{k}: {donor}'s version uses {sorted(missing)}, not in {target}; skipped")
            continue
        if not any(key(r.equation) == k for r in a_rxns):
            notes.append(f"{k}: not in {target}; {donor}'s version added")
        replace[k] = donors
        swapped.append(k)

    reactions, placed = [], set()
    for r in a_rxns:
        k = key(r.equation)
        if k in replace:
            if k not in placed:
                reactions += [plain(d.input_data) for d in replace[k]]
                placed.add(k)
        else:
            reactions.append(plain(r.input_data))
    for k in replace:
        if k not in placed:
            reactions += [plain(d.input_data) for d in replace[k]]

    doc = {
        "units": SI_UNITS,
        "phases": [{
            "name": "gas", "thermo": "ideal-gas", "elements": A.element_names,
            "species": A.species_names, "kinetics": "gas",
            "transport": "mixture-averaged",
            "skip-undeclared-third-bodies": True,
            "state": {"T": 300.0, "P": 101325.0},
        }],
        "species": species,
        "reactions": reactions,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        yaml.safe_dump(doc, f, sort_keys=False, default_flow_style=None, width=4096)
    ct.Solution(out_path)  # check it loads
    return swapped, notes


# ---------- flames ----------
def flame_no(args):
    """Solve one flame; return (label, Su cm/s, NO ppm at 1 cm, error)."""
    label, path, fuel, phi, P, T = args
    try:
        import cantera as ct
        gas = ct.Solution(path)
        gas.TP = T, P * ct.one_atm
        gas.set_equivalence_ratio(phi, parse_fuel(fuel), {"O2": 1.0, "N2": 3.76})
        f = ct.FreeFlame(gas, width=0.03)
        f.set_refine_criteria(ratio=3, slope=0.06, curve=0.12)
        f.transport_model = "mixture-averaged"
        f.solve(loglevel=0, auto=True)
        x, Tp = f.grid, f.T
        no = f.X[gas.species_index("NO"), :] * 1e6
        xf = x[np.argmax(np.gradient(Tp, x))]
        return label, f.velocity[0] * 100, float(np.interp(min(xf + PROBE_M, x[-1]), x, no)), ""
    except Exception as e:
        return label, float("nan"), float("nan"), f"{type(e).__name__}: {str(e).splitlines()[0][:120]}"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--target", required=True, help="mechanism to change (folder name in mechs/)")
    p.add_argument("--donor", required=True, help="mechanism the swapped data comes from")
    p.add_argument("--fuel", required=True)
    p.add_argument("--phi", type=float, required=True)
    p.add_argument("--pressure", type=float, default=1.0, help="atm")
    p.add_argument("--temp", type=float, default=298.0, help="K")
    p.add_argument("--reactions", nargs="*", default=[])
    p.add_argument("--reaction-file", default=None)
    p.add_argument("--name", default="", help="extra label for the output files, e.g. top3")
    p.add_argument("--workers", type=int, default=max(1, cpu_count() - 1))
    a = p.parse_args()

    rx = list(a.reactions)
    if a.reaction_file:
        with open(a.reaction_file, encoding="utf-8") as f:
            rx += [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
    if not rx:
        raise SystemExit("List at least one reaction with --reactions or --reaction-file.")
    keys = list(dict.fromkeys(key(r) for r in rx))
    shown = {}
    for r in rx:
        shown.setdefault(key(r), r)  # label each swap the way you typed it

    t0 = time.time()
    cond = f"{a.fuel.replace(':', '').replace(',', '_')}_phi{a.phi}_P{a.pressure}"
    os.makedirs("swap_mechs", exist_ok=True)
    tag = f"{a.target}_from_{a.donor}" + (f"_{a.name}" if a.name else "")

    # build every modified mechanism
    cases = [("A: " + a.target, mech_path(a.target)), ("B: " + a.donor, mech_path(a.donor))]
    notes_all, swapped_all = [], []
    for i, k in enumerate(keys, 1):
        path = os.path.join("swap_mechs", f"{tag}_r{i}.yaml")
        swapped, notes = build_yaml(a.target, a.donor, [k], False, path)
        notes_all += notes
        if swapped:
            cases.append((f"swap: {shown[k]}", path))
            swapped_all.append(k)
    path = os.path.join("swap_mechs", f"{tag}_all.yaml")
    build_yaml(a.target, a.donor, swapped_all, False, path)
    cases.append(("all listed reactions", path))
    path = os.path.join("swap_mechs", f"{tag}_thermo.yaml")
    build_yaml(a.target, a.donor, [], True, path)
    cases.append(("thermo only", path))
    path = os.path.join("swap_mechs", f"{tag}_all_thermo.yaml")
    build_yaml(a.target, a.donor, swapped_all, True, path)
    cases.append(("all reactions + thermo", path))
    for n in notes_all:
        print("note:", n)

    jobs = [(lbl, pth, a.fuel, a.phi, a.pressure, a.temp) for lbl, pth in cases]
    print(f"{len(jobs)} flames on {min(a.workers, len(jobs))} workers...")
    with Pool(min(a.workers, len(jobs))) as pool:
        res = {r[0]: r for r in pool.imap_unordered(flame_no, jobs)}

    noA, noB = res[cases[0][0]][2], res[cases[1][0]][2]
    gap = noB - noA
    rows = []
    for lbl, _ in cases:
        _, su, no, err = res[lbl]
        closed = 100 * (no - noA) / gap if np.isfinite(no) and gap != 0 else float("nan")
        rows.append({"case": lbl, "Su_cm_s": su, "NO_1cm_ppm": no,
                     "gap_closed_pct": closed, "error": err})

    out = f"swap_{tag}_{cond}.csv"
    with open(out, "w", newline="") as f:
        f.write(f"# target={a.target} donor={a.donor} fuel={a.fuel} phi={a.phi} "
                f"P={a.pressure} atm T={a.temp} K NO_A={noA:.2f} NO_B={noB:.2f}\n")
        for n in notes_all:
            f.write(f"# note: {n}\n")
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plot = [r for r in rows[2:] if np.isfinite(r["gap_closed_pct"])][::-1]
    fig, ax = plt.subplots(figsize=(8, 0.45 * len(plot) + 1.5))
    ax.barh([r["case"] for r in plot], [r["gap_closed_pct"] for r in plot])
    ax.axvline(0, color="k", lw=0.8)
    ax.axvline(100, color="k", lw=0.8, ls="--")
    ax.axvline(70, color="gray", lw=0.8, ls=":")
    ax.set_xlabel(f"NO gap closed (%)   [{a.target} {noA:.0f} ppm -> {a.donor} {noB:.0f} ppm]")
    ax.set_title(f"Swap into {a.target} from {a.donor}: {a.fuel}, phi={a.phi}, {a.pressure} atm", fontsize=10)
    plt.tight_layout()
    plt.savefig(out.replace(".csv", ".png"), dpi=130)

    print(f"\nNO: {a.target} = {noA:.1f} ppm, {a.donor} = {noB:.1f} ppm (gap {gap:+.1f})")
    for r in rows[2:]:
        print(f"  {r['gap_closed_pct']:7.1f}%  {r['case']}  {r['error']}")
    print(f"Done in {time.time() - t0:.0f} s. Saved {out} and chart.")


if __name__ == "__main__":
    main()

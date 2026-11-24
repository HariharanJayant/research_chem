"""
nudge_test.py — sensitivity of NO (and flame speed) to every reaction in a mechanism.

For one flame condition it:
  1. Solves the baseline flame.
  2. Flame speed: gets every reaction's sensitivity at once (Cantera's adjoint method).
  3. NO: for each reaction, multiplies its rate by (1 + dk), re-solves, measures NO
     1 cm past the flame front, and computes the normalized sensitivity
         S_NO = (NO_new - NO_base) / NO_base / dk      ( = d ln NO / d ln k )
     Reactions are split across CPU cores; each core solves its own baseline once.

Output: CSV with one row per reaction, sorted by |S_NO|, plus a bar chart of the top 15.

Usage:
  python nudge_test.py --mech gri30.yaml --fuel CH4:1 --phi 1.0 --pressure 1 --temp 300
  python nudge_test.py --mech mei2020.yaml --fuel NH3:1 --phi 1.2 --pressure 1 --temp 298
  # quick test on only the first 20 reactions:
  python nudge_test.py --mech gri30.yaml --fuel CH4:1 --phi 1.0 --max-reactions 20
"""

import argparse
import csv
import os
import time
from multiprocessing import Pool, cpu_count

import numpy as np

PROBE_CM = 1.0  # NO measured this far downstream of the flame front (same as batch_runner)


def parse_fuel(text):
    return {k.strip(): float(v) for k, v in (p.split(":") for p in text.split(","))}


def build_flame(mech, fuel, phi, P_atm, T_K, width=0.03):
    import cantera as ct
    gas = ct.Solution(mech)
    gas.TP = T_K, P_atm * ct.one_atm
    gas.set_equivalence_ratio(phi, parse_fuel(fuel), {"O2": 1.0, "N2": 3.76})
    flame = ct.FreeFlame(gas, width=width)
    flame.set_refine_criteria(ratio=3, slope=0.06, curve=0.12)
    flame.transport_model = "mixture-averaged"
    flame.solve(loglevel=0, auto=True)
    return gas, flame


def no_at_probe(gas, flame):
    x, T = flame.grid, flame.T
    no = flame.X[gas.species_index("NO"), :] * 1e6
    x_front = x[np.argmax(np.gradient(T, x))]
    return float(np.interp(min(x_front + PROBE_CM / 100, x[-1]), x, no))


def worker(args):
    """Solve baseline once, then nudge each reaction in this chunk."""
    mech, fuel, phi, P, T, indices, dk = args
    gas, flame = build_flame(mech, fuel, phi, P, T)
    no0 = no_at_probe(gas, flame)
    out = []
    for i in indices:
        try:
            gas.set_multiplier(1.0)
            gas.set_multiplier(1.0 + dk, i)
            flame.solve(loglevel=0, refine_grid=False)
            s = (no_at_probe(gas, flame) - no0) / no0 / dk
            out.append((i, s, ""))
        except Exception as e:
            out.append((i, float("nan"), f"{type(e).__name__}"))
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--mech", required=True)
    p.add_argument("--fuel", required=True)
    p.add_argument("--phi", type=float, required=True)
    p.add_argument("--pressure", type=float, default=1.0, help="atm")
    p.add_argument("--temp", type=float, default=298.0, help="K")
    p.add_argument("--dk", type=float, default=0.05, help="fractional nudge (0.05 = +5%%)")
    p.add_argument("--max-reactions", type=int, default=None, help="test on first N only")
    p.add_argument("--workers", type=int, default=max(1, cpu_count() - 1))
    p.add_argument("--out", default=None)
    a = p.parse_args()

    t0 = time.time()
    tag = (f"{os.path.splitext(os.path.basename(a.mech))[0]}_"
           f"{a.fuel.replace(':', '').replace(',', '_')}_phi{a.phi}_P{a.pressure}")
    out_csv = a.out or f"nudge_{tag}.csv"

    # Baseline + adjoint flame-speed sensitivities (all reactions, one shot)
    gas, flame = build_flame(a.mech, a.fuel, a.phi, a.pressure, a.temp)
    if "NO" not in gas.species_names:
        raise SystemExit("This mechanism has no NO species.")
    su0 = flame.velocity[0] * 100
    no0 = no_at_probe(gas, flame)
    s_su = flame.get_flame_speed_reaction_sensitivities()
    print(f"Baseline: Su = {su0:.3f} cm/s, NO({PROBE_CM:g} cm) = {no0:.2f} ppm, "
          f"{gas.n_reactions} reactions")

    n = gas.n_reactions if a.max_reactions is None else min(a.max_reactions, gas.n_reactions)
    chunks = [c.tolist() for c in np.array_split(np.arange(n), min(a.workers, n)) if len(c)]
    jobs = [(a.mech, a.fuel, a.phi, a.pressure, a.temp, c, a.dk) for c in chunks]
    print(f"Nudging {n} reactions by +{a.dk:.0%} on {len(chunks)} workers...")

    results = {}
    with Pool(len(chunks)) as pool:
        for done, chunk in enumerate(pool.imap_unordered(worker, jobs), 1):
            for i, s, err in chunk:
                results[i] = (s, err)
            print(f"  chunk {done}/{len(chunks)} finished")

    rows = [{"index": i, "reaction": gas.reaction(i).equation,
             "S_NO": results[i][0], "S_Su": float(s_su[i]), "error": results[i][1]}
            for i in range(n)]
    rows.sort(key=lambda r: -abs(r["S_NO"]) if np.isfinite(r["S_NO"]) else 0)

    with open(out_csv, "w", newline="") as f:
        f.write(f"# mech={a.mech} fuel={a.fuel} phi={a.phi} P={a.pressure} atm "
                f"T={a.temp} K dk={a.dk} Su0={su0:.4f} cm/s NO0={no0:.4f} ppm\n")
        w = csv.DictWriter(f, fieldnames=["index", "reaction", "S_NO", "S_Su", "error"])
        w.writeheader()
        w.writerows(rows)

    # Top-15 bar chart
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    top = [r for r in rows if np.isfinite(r["S_NO"])][:15][::-1]
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.barh([r["reaction"] for r in top], [r["S_NO"] for r in top])
    ax.axvline(0, color="k", lw=0.8)
    ax.set_xlabel("Normalized NO sensitivity, d ln NO / d ln k")
    ax.set_title(f"{os.path.basename(a.mech)}  {a.fuel}  phi={a.phi}  {a.pressure} atm")
    plt.tight_layout()
    plt.savefig(out_csv.replace(".csv", ".png"), dpi=130)

    fails = sum(1 for r in rows if r["error"])
    print(f"Done in {time.time() - t0:.0f} s. {fails} failed. Saved {out_csv} and chart.")
    print("Top 5 for NO:")
    for r in rows[:5]:
        print(f"  {r['S_NO']:+.3f}  {r['reaction']}")


if __name__ == "__main__":
    main()

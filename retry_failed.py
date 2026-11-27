"""
retry_failed.py — re-solves flames that failed in batch_runner.py by "walking" to them
from a neighbouring condition that did converge (numerical continuation).

Why: a flame that fails from a cold start often converges if the solver starts from a
nearby converged flame. This script solves the nearest converged phi first, then steps
phi toward the failed value in small increments, re-using each solution as the starting
guess for the next. Only the final, target flame is recorded. Physics, mechanism and
settings are identical to batch_runner.py, so results are directly comparable.

Usage:
  python retry_failed.py --results results_main.csv
  python retry_failed.py --results results_main.csv --step 0.0125

Converged results are appended to the same CSV (batch_runner then sees them as done).
"""

import argparse
import csv
import os
import time

import numpy as np

from batch_runner import FIELDS, parse_fuel

PROBE_M = 0.01


def record(flame, gas, mech, fuel, phi, P, T, t0):
    x, Tp = flame.grid, flame.T
    no = flame.X[gas.species_index("NO"), :] * 1e6
    x_front = x[np.argmax(np.gradient(Tp, x))]
    x_probe = x_front + PROBE_M
    return {
        "mechanism": os.path.basename(mech), "fuel": fuel, "phi": phi,
        "P_atm": P, "T_K": T, "converged": True,
        "Su_cm_s": flame.velocity[0] * 100,
        "NO_outlet_ppm": float(no[-1]),
        "NO_1cm_ppm": float(np.interp(x_probe, x, no)) if x_probe <= x[-1] else "",
        "T_max_K": float(Tp.max()), "grid_points": len(x),
        "domain_cm": (x[-1] - x[0]) * 100,
        "runtime_s": round(time.time() - t0, 2),
        "error": "solved by continuation",
    }


def walk(mech_path, fuel, phi_start, phi_target, P, T, step):
    import cantera as ct
    t0 = time.time()
    gas = ct.Solution(mech_path)
    gas.TP = T, P * ct.one_atm
    gas.set_equivalence_ratio(phi_start, parse_fuel(fuel), {"O2": 1.0, "N2": 3.76})
    flame = ct.FreeFlame(gas, width=0.03)
    flame.set_refine_criteria(ratio=3, slope=0.06, curve=0.12)
    flame.transport_model = "mixture-averaged"
    flame.solve(loglevel=0, auto=True)
    n = max(1, int(np.ceil(abs(phi_target - phi_start) / step)))
    for ph in np.linspace(phi_start, phi_target, n + 1)[1:]:
        gas.TP = T, P * ct.one_atm
        gas.set_equivalence_ratio(ph, parse_fuel(fuel), {"O2": 1.0, "N2": 3.76})
        flame.inlet.X = gas.X
        flame.solve(loglevel=0, refine_grid=True)
        print(f"    phi={ph:.4f}: Su={flame.velocity[0]*100:.3f} cm/s")
    return record(flame, gas, mech_path, fuel, phi_target, P, T, t0)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--results", required=True)
    p.add_argument("--mechdir", default="mechs")
    p.add_argument("--step", type=float, default=0.025, help="phi step size")
    a = p.parse_args()

    with open(a.results, newline="") as f:
        rows = list(csv.DictReader(f))
    ok = {(r["mechanism"], r["fuel"], round(float(r["P_atm"]), 4), round(float(r["T_K"]), 2),
           round(float(r["phi"]), 4)) for r in rows if r["converged"] == "True"}
    failed = {(r["mechanism"], r["fuel"], round(float(r["P_atm"]), 4), round(float(r["T_K"]), 2),
               round(float(r["phi"]), 4)) for r in rows if r["converged"] != "True"} - ok
    print(f"{len(failed)} failed cases to retry")

    for mech, fuel, P, T, phi in sorted(failed):
        done = sorted(k[4] for k in ok if k[:4] == (mech, fuel, P, T))
        if not done:
            print(f"  {mech} {fuel} P={P} phi={phi}: no converged neighbour, skipped")
            continue
        start = min(done, key=lambda v: abs(v - phi))
        name = mech[:-5]
        path = os.path.join(a.mechdir, name, mech)
        print(f"  {mech} {fuel} P={P} atm: walking phi {start} -> {phi}")
        try:
            row = walk(path, fuel, start, phi, P, T, a.step)
        except Exception as e:
            print(f"    still failed: {type(e).__name__}: {str(e).splitlines()[0][:120]}")
            continue
        with open(a.results, "a", newline="") as f:
            csv.DictWriter(f, fieldnames=FIELDS).writerow(row)
        ok.add((mech, fuel, P, T, phi))
        print(f"    OK: Su={row['Su_cm_s']:.3f} cm/s, NO(1 cm)={row['NO_1cm_ppm']:.1f} ppm "
              f"({row['runtime_s']:.0f} s)")


if __name__ == "__main__":
    main()

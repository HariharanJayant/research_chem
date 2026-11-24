"""
batch_runner.py — runs freely-propagating premixed flames for many
(mechanism, fuel, equivalence ratio, pressure, temperature) cases in parallel.

For each case it records:
  - laminar flame speed (cm/s)
  - NO at the outlet and NO 1 cm downstream of the flame front (ppm, wet)
  - peak temperature, whether the solve converged, and runtime

Results go to a CSV. If the run is interrupted, re-running the same command
skips cases already in the CSV (resume). Failed cases are logged, not fatal.

Usage examples:
  python batch_runner.py --mech gri30.yaml --fuel CH4:1 --phi 0.7 1.4 8 \
      --pressure 1 --temp 300 --out results_gri30.csv

  # NH3/H2 blend (30% H2 by mole in the fuel), several mechanisms at once:
  python batch_runner.py --mech mechs/mei2020.yaml mechs/glarborg2018.yaml \
      --fuel NH3:0.7,H2:0.3 --phi 0.8 1.4 7 --pressure 1 5 --temp 298 \
      --out results_nh3h2.csv
"""

import argparse
import csv
import os
import time
import traceback
from multiprocessing import Pool, cpu_count

import numpy as np

FIELDS = [
    "mechanism", "fuel", "phi", "P_atm", "T_K",
    "converged", "Su_cm_s", "NO_outlet_ppm", "NO_1cm_ppm",
    "T_max_K", "grid_points", "domain_cm", "runtime_s", "error",
]


def parse_fuel(text):
    """'NH3:0.7,H2:0.3' -> {'NH3': 0.7, 'H2': 0.3}"""
    out = {}
    for part in text.split(","):
        name, val = part.split(":")
        out[name.strip()] = float(val)
    return out


def run_flame(mech, fuel, phi, P_atm, T_K, width=0.03):
    """Solve one flame. Never raises: errors come back in the 'error' field."""
    import cantera as ct  # imported here so each worker process loads it

    row = {"mechanism": os.path.basename(mech), "fuel": fuel, "phi": phi,
           "P_atm": P_atm, "T_K": T_K, "converged": False, "error": ""}
    t0 = time.time()
    try:
        gas = ct.Solution(mech)
        gas.TP = T_K, P_atm * ct.one_atm
        gas.set_equivalence_ratio(phi, parse_fuel(fuel), {"O2": 1.0, "N2": 3.76})

        flame = ct.FreeFlame(gas, width=width)
        flame.set_refine_criteria(ratio=3, slope=0.06, curve=0.12)
        flame.transport_model = "mixture-averaged"
        flame.solve(loglevel=0, auto=True)

        x = flame.grid
        T = flame.T
        row["Su_cm_s"] = flame.velocity[0] * 100
        row["T_max_K"] = float(T.max())
        row["grid_points"] = len(x)
        row["domain_cm"] = (x[-1] - x[0]) * 100

        if "NO" in gas.species_names:
            no = flame.X[gas.species_index("NO"), :] * 1e6
            row["NO_outlet_ppm"] = float(no[-1])
            # flame front = location of steepest temperature rise
            x_front = x[np.argmax(np.gradient(T, x))]
            x_probe = x_front + 0.01
            row["NO_1cm_ppm"] = (float(np.interp(x_probe, x, no))
                                 if x_probe <= x[-1] else "")
        row["converged"] = True
    except Exception as e:  # solver failure, bad mechanism, etc.
        row["error"] = f"{type(e).__name__}: {str(e).splitlines()[0][:200]}"
    row["runtime_s"] = round(time.time() - t0, 2)
    return row


def _worker(args):
    return run_flame(*args)


def case_key(mech, fuel, phi, P, T):
    return (os.path.basename(mech), fuel, f"{phi:.4f}", f"{P:.4f}", f"{T:.2f}")


def load_done(path):
    """Cases already finished (successfully) in an existing CSV."""
    done = set()
    if os.path.exists(path):
        with open(path, newline="") as f:
            for r in csv.DictReader(f):
                if r["converged"] == "True":
                    done.add((r["mechanism"], r["fuel"],
                              f"{float(r['phi']):.4f}",
                              f"{float(r['P_atm']):.4f}",
                              f"{float(r['T_K']):.2f}"))
    return done


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--mech", nargs="+", required=True)
    p.add_argument("--fuel", nargs="+", required=True,
                   help="e.g. NH3:1  or  NH3:0.7,H2:0.3")
    p.add_argument("--phi", nargs=3, type=float, metavar=("START", "STOP", "N"),
                   required=True)
    p.add_argument("--pressure", nargs="+", type=float, default=[1.0],
                   help="atm")
    p.add_argument("--temp", nargs="+", type=float, default=[298.0], help="K")
    p.add_argument("--out", default="results.csv")
    p.add_argument("--workers", type=int, default=max(1, cpu_count() - 1))
    a = p.parse_args()

    phis = np.linspace(a.phi[0], a.phi[1], int(a.phi[2]))
    cases = [(m, f, float(ph), P, T)
             for m in a.mech for f in a.fuel for ph in phis
             for P in a.pressure for T in a.temp]

    done = load_done(a.out)
    todo = [c for c in cases if case_key(*c) not in done]
    print(f"{len(cases)} cases total, {len(cases) - len(todo)} already done, "
          f"{len(todo)} to run on {a.workers} workers")

    new_file = not os.path.exists(a.out)
    with open(a.out, "a", newline="") as f, \
         open(a.out.replace(".csv", "_failures.log"), "a") as log:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            w.writeheader()
        with Pool(a.workers) as pool:
            for i, row in enumerate(pool.imap_unordered(_worker, todo), 1):
                w.writerow(row)
                f.flush()  # so a crash never loses finished cases
                status = (f"Su={row['Su_cm_s']:.2f} cm/s" if row["converged"]
                          else "FAILED")
                print(f"[{i}/{len(todo)}] {row['mechanism']} {row['fuel']} "
                      f"phi={row['phi']:.3f} P={row['P_atm']} atm: {status}")
                if not row["converged"]:
                    log.write(f"{row}\n")


if __name__ == "__main__":
    main()

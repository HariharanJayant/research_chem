"""
extract_flame_data.py — pulls every measured ammonia laminar flame speed out of the
ChemKED database (github.com/pr-omethe-us/ChemKED-database, CC BY 4.0) into one CSV.

These are real experimental measurements, curated by the ELTE Chemical Kinetics
Laboratory (ReSpecTh) and converted to ChemKED. Each row keeps the DOI of the
paper the measurement came from, so every validation point is traceable.

Output columns:
  source, doi, year, apparatus, file, P_atm, T_K, phi (reported; computed if not
  reported), phi_calc (from composition, a cross-check), X_NH3, X_H2, X_CO, X_O2, X_N2,
  X_He, X_other, H2_frac_fuel (H2 / (NH3 + H2) by mole), diluent_O2_ratio (N2 / O2),
  Su_cm_s, unc_cm_s, fuel_label, is_air (N2/O2 within 3.70 - 3.82, no He),
  in_scope (NH3/H2 only, in air, 290-305 K: the conditions this project simulates)

Usage:
  python extract_flame_data.py path/to/ChemKED-database/ammonia
"""

import csv
import glob
import os
import sys

import yaml


def qty(text):
    """'1 atm' -> (1.0, 'atm')"""
    v, *u = str(text).split()
    return float(v), (u[0] if u else "")


def to_atm(v, u):
    return {"atm": v, "bar": v / 1.01325, "Pa": v / 101325, "kPa": v / 101.325,
            "MPa": v * 1e6 / 101325, "torr": v / 760}[u]


def to_K(v, u):
    return v + 273.15 if u in ("degC", "C") else v


def first(x):
    return x[0] if isinstance(x, list) else x


def main(root):
    rows = []
    for path in sorted(glob.glob(os.path.join(root, "*", "*.yaml"))):
        with open(path, encoding="utf-8") as f:
            d = yaml.safe_load(f)
        if "burning velocity" not in d.get("experiment-type", ""):
            continue
        ref = d.get("reference", {})
        common = d.get("common-properties", {}) or {}
        for dp in d["datapoints"]:
            P = dp.get("pressure", common.get("pressure"))
            T = dp.get("temperature", common.get("temperature"))
            comp = dp.get("composition", common.get("composition"))
            if P is None or T is None or comp is None:
                continue
            P_atm = to_atm(*qty(first(P)))
            T_K = to_K(*qty(first(T)))
            scale = 0.01 if comp.get("kind") == "mole percent" else 1.0
            X = {s["species-name"].upper(): float(first(s["amount"])) * scale
                 for s in comp["species"]}
            nh3, h2 = X.get("NH3", 0.0), X.get("H2", 0.0)
            o2, n2 = X.get("O2", 0.0), X.get("N2", 0.0)
            co, he = X.get("CO", 0.0), X.get("HE", 0.0)
            other = sum(v for k, v in X.items() if k not in ("NH3", "H2", "O2", "N2", "CO", "HE"))
            lbv = dp["laminar-burning-velocity"]
            su, su_u = qty(lbv[0])
            unc = ""
            if len(lbv) > 1 and isinstance(lbv[1], dict) and "uncertainty" in lbv[1]:
                uv, uu = qty(lbv[1]["uncertainty"])
                unc = uv if uu == "cm/s" else (uv * su if uu == "" else "")
                if lbv[1].get("uncertainty-type") == "relative":
                    unc = round(uv * su, 4)
            # stoichiometry: NH3 + 0.75 O2, H2 + 0.5 O2, CO + 0.5 O2
            phi_calc = round((0.75 * nh3 + 0.5 * h2 + 0.5 * co) / o2, 4) if o2 else ""
            phi = dp.get("equivalence-ratio")
            phi = qty(first(phi))[0] if phi is not None else phi_calc
            fuel = nh3 + h2 + co
            rows.append({
                "source": os.path.basename(os.path.dirname(path)),
                "doi": ref.get("doi", ""),
                "year": ref.get("year", ""),
                "apparatus": d.get("apparatus", {}).get("kind", ""),
                "file": os.path.basename(path),
                "P_atm": round(P_atm, 4),
                "T_K": T_K,
                "phi": phi,
                "phi_calc": phi_calc,
                "X_NH3": nh3, "X_H2": h2, "X_CO": co, "X_O2": o2, "X_N2": n2, "X_He": he,
                "X_other": round(other, 6),
                "H2_frac_fuel": round(h2 / fuel, 3) if fuel else "",
                "diluent_O2_ratio": round(n2 / o2, 3) if o2 else "",
                "Su_cm_s": su if su_u == "cm/s" else su * 100,
                "unc_cm_s": unc,
                "fuel_label": ",".join(f"{k}:{round(v / fuel, 3)}" for k, v in (("NH3", nh3), ("H2", h2), ("CO", co)) if v) if fuel else "",
                "is_air": bool(o2) and 3.70 <= n2 / o2 <= 3.82 and other + he < 1e-6,
                "in_scope": (bool(o2) and 3.70 <= n2 / o2 <= 3.82 and co + he + other < 1e-6
                             and 290 <= T_K <= 305),
            })
    # The same measurement often appears in several ChemKED files from one paper
    # (e.g. the pure-NH3 point opens both an NH3/H2 and an NH3/CO series). Keep one.
    seen, unique = set(), []
    for r in rows:
        key = (r["source"], r["P_atm"], r["T_K"], round(r["X_NH3"], 4), round(r["X_H2"], 4),
               round(r["X_CO"], 4), round(r["X_O2"], 4), r["Su_cm_s"])
        if key not in seen:
            seen.add(key)
            unique.append(r)
    print(f"{len(rows) - len(unique)} duplicate rows removed")
    rows = unique

    out = "experimental_flame_speeds.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} flame-speed points from "
          f"{len({r['source'] for r in rows})} papers -> {out}")

    scope = [r for r in rows if r["in_scope"]]
    with open("validation_targets_inscope.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(scope)
    print(f"{len(scope)} in-scope points (NH3/H2/air, ~298 K) from "
          f"{len({r['source'] for r in scope})} papers -> validation_targets_inscope.csv")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "ChemKED-database/ammonia")

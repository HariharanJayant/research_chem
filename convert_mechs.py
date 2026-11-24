"""
convert_mechs.py — converts every CHEMKIN mechanism in mechs/<name>/ to Cantera
YAML and checks that each one loads and is usable for flame simulations.

Folder layout expected (one folder per mechanism):
  mechs/<name>/chem.*   reactions (chem.inp, chem.dat, mech.dat, chem.txt ...)
  mechs/<name>/therm*   thermo data
  mechs/<name>/tran*    transport data (needed for flame simulations)
A folder that already holds <name>.yaml and no CHEMKIN files is just checked.

Output: mechs/<name>/<name>.yaml for each, plus mechanism_check.csv.
This only loads the files. It runs no flame simulations.

Usage:  python convert_mechs.py            (all folders in mechs/)
        python convert_mechs.py Glarborg   (one folder)
"""

import csv
import glob
import os
import sys

import cantera as ct
from cantera import ck2yaml

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mechs")


def find(folder, patterns):
    for p in patterns:
        hits = sorted(glob.glob(os.path.join(folder, p)))
        if hits:
            return hits[0]
    return None


def merge_duplicate_plog(path):
    """Some mechanisms write one PLOG rate as two DUPLICATE reactions, one with
    negative A values. Cantera 3 rejects the negative one on its own, but the two
    are meant to be summed. Cantera sums several Arrhenius terms given at the
    same pressure, so merging the pair into one PLOG reaction is mathematically
    identical. Returns the number of pairs merged."""
    from ruamel.yaml import YAML
    yml = YAML()
    yml.width = 4096
    import re
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    # stray control characters copied from CHEMKIN comments break the YAML reader
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
    data = yml.load(text)
    rxns = data["reactions"]
    groups = {}
    for i, r in enumerate(rxns):
        if r.get("type") == "pressure-dependent-Arrhenius" and r.get("duplicate"):
            groups.setdefault(r["equation"], []).append(i)
    drop, merged = set(), 0
    for eq, idx in groups.items():
        if len(idx) < 2:
            continue
        has_neg = any(float(k["A"]) < 0 for i in idx for k in rxns[i]["rate-constants"])
        if not has_neg:
            continue
        keep = rxns[idx[0]]
        for i in idx[1:]:
            keep["rate-constants"].extend(rxns[i]["rate-constants"])
            drop.add(i)
        keep["rate-constants"].sort(key=lambda k: float(str(k["P"]).split()[0]))
        others = [r for r in rxns if r["equation"] == eq and r is not keep
                  and rxns.index(r) not in drop]
        if not others:
            keep.pop("duplicate", None)
        merged += 1
    if merged:
        data["reactions"] = [r for i, r in enumerate(rxns) if i not in drop]
        with open(path, "w", encoding="utf-8") as f:  # Windows defaults to cp1252
            yml.dump(data, f)
    return merged


def convert(name):
    folder = os.path.join(ROOT, name)
    out = os.path.join(folder, f"{name}.yaml")
    chem = find(folder, ["chem.inp", "chem.dat", "mech.dat", "chem.txt", "*.inp"])
    therm = find(folder, ["therm.dat", "thermo.dat", "thermo.txt", "therm*.txt"])
    tran = find(folder, ["tran.dat", "tran.txt", "trans*.dat"])
    note = ""
    if chem:
        args = [f"--input={chem}", f"--output={out}", "--permissive", "--quiet"]
        if therm:
            args.append(f"--thermo={therm}")
        if tran:
            args.append(f"--transport={tran}")
        if os.path.exists(out):
            os.remove(out)
        ck2yaml.main(args + ["--no-validate"])
        n_merged = merge_duplicate_plog(out)
        note = f"converted from {os.path.basename(chem)}"
        if n_merged:
            note += f"; merged {n_merged} duplicate PLOG group(s)"
    elif os.path.exists(out):
        note = "YAML supplied, not converted"
    else:
        raise FileNotFoundError("no CHEMKIN reaction file and no YAML")

    gas = ct.Solution(out)
    has_tran = gas.transport_model not in ("none", None, "")
    if has_tran:
        ct.Solution(out, transport_model="mixture-averaged")  # transport data parses
    return {
        "mechanism": name,
        "species": gas.n_species,
        "reactions": gas.n_reactions,
        "has_NH3": "NH3" in gas.species_names,
        "has_NO": "NO" in gas.species_names,
        "has_H2": "H2" in gas.species_names,
        "has_transport": has_tran,
        "has_carbon": "C" in gas.element_names,
        "status": "OK",
        "note": note,
    }


def main():
    names = sys.argv[1:] or sorted(
        d for d in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, d)))
    rows = []
    for n in names:
        try:
            r = convert(n)
        except Exception as e:
            r = {"mechanism": n, "status": "FAILED",
                 "note": f"{type(e).__name__}: {str(e).splitlines()[0][:150]}"}
        rows.append(r)
        print(f"{n:15s} {r['status']:7s} "
              f"{r.get('species', '-')!s:>4} species {r.get('reactions', '-')!s:>4} reactions  "
              f"transport={r.get('has_transport', '-')}  {r['note']}")
    fields = ["mechanism", "species", "reactions", "has_NH3", "has_NO", "has_H2",
              "has_transport", "has_carbon", "status", "note"]
    with open("mechanism_check.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print("Saved mechanism_check.csv")


if __name__ == "__main__":
    main()

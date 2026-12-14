#!/usr/bin/env python3
"""
validate_specs.py - check that every damaged specification used by the main
experiment is still a valid OpenAPI 3 document.

It rebuilds exactly the specifications that experiment/run_experiment.py
scans (same id modes, analyses, fractions and seeds), validates each one with
openapi-spec-validator, and writes one row per specification to
results/spec_validity.csv. No API server is needed.

    pip install openapi-spec-validator
    python analysis/validate_specs.py
"""
import csv
import json
import os
import random
import subprocess
import sys
from collections import Counter

from openapi_spec_validator import validate

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API_DIR = os.path.join(ROOT, "target-api")
sys.path.insert(0, os.path.join(ROOT, "experiment"))
from degrade_spec import degrade, ladder, DIMENSIONS  # noqa: E402

ID_MODES = ("seq", "spread", "uuid")
FRACTIONS = (0.0, 0.25, 0.5, 0.75, 1.0)
TRIALS = 10                     # same as run_experiment.py
OUT = os.path.join(ROOT, "results", "spec_validity.csv")


def regen(id_mode):
    env = dict(os.environ, ID_MODE=id_mode)
    subprocess.run(["node", "scripts/gen_meta.js"], cwd=API_DIR, env=env,
                   check=True, stdout=subprocess.DEVNULL)


def check(spec):
    try:
        validate(spec)
        return True, ""
    except Exception as exc:                      # report the first error line
        return False, str(exc).splitlines()[0][:160]


def trials_for(frac):
    return 1 if frac <= 0.0 or frac >= 1.0 else TRIALS


def main():
    rows = []
    try:
        for id_mode in ID_MODES:
            regen(id_mode)
            with open(os.path.join(API_DIR, "openapi.json"), encoding="utf-8") as f:
                gold = json.load(f)
            with open(os.path.join(ROOT, "ground_truth.json"), encoding="utf-8") as f:
                gt = json.load(f)["endpoints"]
            vuln = {k for k, v in gt.items() if v}

            for level in range(6):
                ok, err = check(ladder(gold, level))
                rows.append([id_mode, "ladder", f"L{level}", "", "", ok, err])
            for dim in DIMENSIONS:
                for frac in FRACTIONS:
                    for t in range(trials_for(frac)):
                        spec, _ = degrade(gold, dim, frac, random.Random(t))
                        ok, err = check(spec)
                        rows.append([id_mode, "ofat", dim, frac, t, ok, err])
            for dim in ("endpoint", "examples"):
                for frac in FRACTIONS:
                    for t in range(trials_for(frac)):
                        spec, _ = degrade(gold, dim, frac, random.Random(t),
                                          vulnerable_set=vuln, biased=True)
                        ok, err = check(spec)
                        rows.append([id_mode, "biased", dim, frac, t, ok, err])
    finally:
        regen("seq")                               # leave the default files

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id_mode", "analysis", "condition", "fraction", "seed", "valid", "first_error"])
        w.writerows(rows)

    total = Counter(r[5] for r in rows)
    print(f"{len(rows)} specifications checked: {total[True]} valid, {total[False]} invalid")
    bad = Counter((r[1], r[2]) for r in rows if not r[5])
    for (analysis, cond), n in sorted(bad.items()):
        print(f"  invalid: {analysis} {cond}: {n}")
    print(f"Written to {OUT}")


if __name__ == "__main__":
    main()

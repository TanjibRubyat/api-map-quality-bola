"""Extension F: run AuthProbe on the degraded specifications.

AuthProbe (https://github.com/jbarach2012/AuthProbe, Apache 2.0) logs in as two
users, lists each user's own objects, and checks whether one user can read the
other's. It finds ids only through documented list endpoints, so this runner
starts the testbed through list_server.js, which adds one list endpoint per
resource and leaves target-api unchanged.

Conditions per id mode and safe mode (deterministic, so each runs once):
  complete, each of the five dimensions removed from all 24 object endpoints,
  and "list", where the list endpoints exist but are not documented.

Setup (once), outside this repository:
    git clone https://github.com/jbarach2012/AuthProbe.git
    cd AuthProbe && git checkout d9cb4bd && pip install requests pyyaml
Run from the project folder:
    python experiment/authprobe/run_authprobe.py --authprobe path/to/AuthProbe
Results: results/extension/authprobe_results.csv
"""
import argparse
import copy
import csv
import json
import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
API_DIR = os.path.join(ROOT, "target-api")
sys.path[:0] = [os.path.join(ROOT, "experiment"), os.path.join(ROOT, "tester")]

from degrade_spec import DIMENSIONS, degrade, object_paths  # noqa: E402
from run_experiment import load_json, regen_spec, score, stop_server, wait_for_health  # noqa: E402

TOKENS = {"alice": "token-alice", "bob": "token-bob"}


def add_lists(spec, collections):
    """Document one list endpoint per resource."""
    spec = copy.deepcopy(spec)
    for path in collections:
        spec["paths"][path] = {"get": {
            "summary": "List the caller's own objects",
            "security": [{"bearerAuth": []}],
            "responses": {"200": {"description": "The caller's own objects"}}}}
    return spec


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--authprobe", required=True, help="path to the AuthProbe clone")
    ap.add_argument("--port", type=int, default=3002)
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "extension",
                                                  "authprobe_results.csv"))
    args = ap.parse_args()
    sys.path.insert(0, os.path.abspath(args.authprobe))
    from authprobe.config import load_config
    from authprobe.scanner import scan

    truth = load_json(os.path.join(ROOT, "ground_truth.json"))["endpoints"]
    vuln = {k for k, v in truth.items() if v}
    base_url = f"http://127.0.0.1:{args.port}"
    rows = []
    for id_mode in ("seq", "spread", "uuid"):
        regen_spec(id_mode)
        gold = load_json(os.path.join(API_DIR, "openapi.json"))
        collections = [p.rsplit("/", 1)[0] for p in object_paths(gold)]
        conditions = [("complete", add_lists(gold, collections))]
        for dim in DIMENSIONS:
            damaged, _ = degrade(gold, dim, 1.0, random.Random(0))
            conditions.append((dim, add_lists(damaged, collections)))
        conditions.append(("list", gold))
        for safe_mode in ("deny", "owndata"):
            env = dict(os.environ, ID_MODE=id_mode, SAFE_MODE=safe_mode, PORT=str(args.port))
            kwargs = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
                      if os.name == "nt" else {"start_new_session": True})
            server = subprocess.Popen(["node", os.path.join(HERE, "list_server.js")], env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                      **kwargs)
            try:
                if not wait_for_health(base_url):
                    sys.exit(f"testbed did not start on port {args.port}")
                for name, spec in conditions:
                    with tempfile.TemporaryDirectory() as tmp:
                        spec_file = os.path.join(tmp, "openapi.json")
                        with open(spec_file, "w", encoding="utf-8") as f:
                            json.dump(spec, f)
                        cfg = os.path.join(tmp, "config.yaml")
                        with open(cfg, "w", encoding="utf-8") as f:
                            json.dump({"target": {"base_url": base_url, "spec": spec_file},
                                       "identities": [{"name": u, "headers": {
                                           "Authorization": f"Bearer {t}"}}
                                           for u, t in TOKENS.items()]}, f)  # JSON is valid YAML
                        result = scan(load_config(cfg))
                    flagged = {f"GET {x.endpoint}" for x in result.findings
                               if x.probe in ("bola", "idor")} & set(truth)
                    tested = {f"GET {r.fetch_path}" for r in result.resources} & set(truth)
                    recall, precision, fp, coverage = score(
                        {"detected_vulnerable": sorted(flagged),
                         "tested_endpoints": sorted(tested)}, vuln, len(truth))
                    rows.append({"id_mode": id_mode, "safe_mode": safe_mode, "removed": name,
                                 "tp": len(flagged & vuln), "fp": fp, "recall": round(recall, 3),
                                 "precision": "" if precision is None else round(precision, 3),
                                 "coverage": round(coverage, 3)})
                    print(rows[-1], flush=True)
            finally:
                stop_server(server)
    regen_spec("seq")
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {len(rows)} rows to {args.out}")


if __name__ == "__main__":
    main()

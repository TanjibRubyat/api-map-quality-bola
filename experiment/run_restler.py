"""Extension C: run Microsoft RESTler's namespace checker on degraded specifications.

RESTler sends each request as a victim user (bob) and replays it as an attacker
(alice). It reports a bug when the attacker gets any 2xx reply. This script runs
it on the same degraded specifications as the main experiment and scores the
result against the testbed's ground truth.

Conditions per id mode and safe mode (all deterministic, so each runs once):
  - the complete specification
  - each dimension removed from all 24 object endpoints
  - ladder levels 1 to 5

Requirements: Docker running, and the RESTler image built as "restler":
    git clone https://github.com/microsoft/restler-fuzzer.git
    cd restler-fuzzer && docker build -t restler .

Run from the project folder:
    python experiment/run_restler.py
Results: results/extension/restler_results.csv

With --use-examples, RESTler is compiled with UsePathExamples, UseQueryExamples
and UseBodyExamples switched on, so it may use the example values written in the
specification instead of its default dictionary values. Nothing is added by hand.
    python experiment/run_restler.py --use-examples --pilot      (2 runs, check first)
    python experiment/run_restler.py --use-examples              (all 66 runs)

With --swap-users, alice sends the first request and bob replays it.
    python experiment/run_restler.py --swap-users                (all 66 runs)
Results: results/extension/restler_swapped_results.csv
Results: results/extension/restler_examples_results.csv
"""
import argparse
import csv
import glob
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
API_DIR = os.path.join(ROOT, "target-api")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tester"))

from degrade_spec import degrade, ladder, object_paths, DIMENSIONS  # noqa: E402
from run_experiment import load_json, wait_for_health, regen_spec, stop_server, score  # noqa: E402

TOKENS_PY = '''print("{'app1': {}, 'app2': {}}")
print("Authorization: Bearer token-bob")
print("Authorization: Bearer token-alice")
'''
# --swap-users: alice sends the first request and bob replays it
TOKENS_PY_SWAPPED = '''print("{'app1': {}, 'app2': {}}")
print("Authorization: Bearer token-alice")
print("Authorization: Bearer token-bob")
'''
SETTINGS = {"checkers": {"namespacerule": {"trigger_on_dynamic_objects": True,
                                           "trigger_objects": ["/api/"]}}}
BUG_LINE = re.compile(r"GET (/api/[A-Za-z0-9_-]+)/[^\s\\]+ HTTP")


def start_server(id_mode, safe_mode, port):
    env = dict(os.environ, ID_MODE=id_mode, SAFE_MODE=safe_mode, PORT=str(port))
    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen(["node", "server.js"], cwd=API_DIR, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kwargs)


COMPILER_CONFIG = {"SwaggerSpecFilePath": ["/work/openapi.json"],
                   "GrammarOutputDirectoryPath": "/work/Compile",
                   "DiscoverExamples": True,
                   "UsePathExamples": True,
                   "UseQueryExamples": True,
                   "UseBodyExamples": True}
REQ_LINE = re.compile(r"GET (/api/[A-Za-z0-9_-]+/[^\s\\]+) HTTP")


def requested_paths(workdir):
    """Return the object paths RESTler actually requested, from its network logs."""
    seen = []
    for path in glob.glob(os.path.join(workdir, "**", "network.testing.*.txt"), recursive=True):
        text = open(path, encoding="utf-8", errors="replace").read()
        for m in REQ_LINE.finditer(text):
            if m.group(1) not in seen:
                seen.append(m.group(1))
    return seen


def run_restler(spec, workdir, image, port, use_examples=False, swap_users=False):
    """Run RESTler compile + fuzz-lean with the namespace checker on one spec.
    Returns (flagged endpoint keys, error message or "")."""
    if os.path.isdir(workdir):
        shutil.rmtree(workdir)
    os.makedirs(workdir)
    with open(os.path.join(workdir, "openapi.json"), "w", encoding="utf-8") as f:
        json.dump(spec, f, indent=2)
    with open(os.path.join(workdir, "tokens.py"), "w", encoding="utf-8") as f:
        f.write(TOKENS_PY_SWAPPED if swap_users else TOKENS_PY)
    with open(os.path.join(workdir, "settings.json"), "w", encoding="utf-8") as f:
        json.dump(SETTINGS, f, indent=2)
    if not object_paths(spec):
        return set(), "no object endpoints in the specification"
    if use_examples:
        with open(os.path.join(workdir, "config.json"), "w", encoding="utf-8") as f:
            json.dump(COMPILER_CONFIG, f, indent=2)
        compile_cmd = "dotnet /RESTler/restler/Restler.dll compile /work/config.json"
    else:
        compile_cmd = "dotnet /RESTler/restler/Restler.dll compile --api_spec /work/openapi.json"
    cmd = (compile_cmd + " && "
           "G=$(find /work -name grammar.py | head -1) && D=$(dirname $G) && "
           "dotnet /RESTler/restler/Restler.dll fuzz-lean --grammar_file $G "
           "--dictionary_file $D/dict.json --settings /work/settings.json "
           "--enable_checkers namespacerule --no_ssl --host host.docker.internal "
           f"--target_port {port} --token_refresh_command 'python3 /work/tokens.py' "
           "--token_refresh_interval 3600")
    proc = subprocess.run(["docker", "run", "--rm", "-v", f"{os.path.abspath(workdir)}:/work",
                           "-w", "/work", image, "sh", "-c", cmd],
                          capture_output=True, text=True)
    with open(os.path.join(workdir, "restler_output.txt"), "w", encoding="utf-8") as f:
        f.write(proc.stdout + "\n" + proc.stderr)
    flagged = set()
    for path in glob.glob(os.path.join(workdir, "**", "bug_buckets.txt"), recursive=True):
        text = open(path, encoding="utf-8", errors="replace").read()
        for m in BUG_LINE.finditer(text):
            flagged.add(f"GET {m.group(1)}/{{id}}")
    error = "" if proc.returncode == 0 else f"RESTler exit code {proc.returncode}"
    return flagged, error


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--id-modes", default="seq,spread,uuid")
    ap.add_argument("--safe-modes", default="deny,owndata")
    ap.add_argument("--port", type=int, default=3001)
    ap.add_argument("--image", default="restler")
    ap.add_argument("--out", default=None)
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--use-examples", action="store_true",
                    help="compile with UsePathExamples/UseQueryExamples/UseBodyExamples on")
    ap.add_argument("--swap-users", action="store_true",
                    help="alice sends the first request and bob replays it")
    ap.add_argument("--pilot", action="store_true",
                    help="only uuid + deny: complete spec and examples removed")
    args = ap.parse_args()
    tag = "restler_examples" if args.use_examples else "restler"
    if args.swap_users:
        tag += "_swapped"
    if args.out is None:
        args.out = os.path.join(ROOT, "results", "extension", f"{tag}_results.csv")
    if args.workdir is None:
        args.workdir = os.path.join(ROOT, f"{tag}_runs")
    if args.pilot:
        args.id_modes, args.safe_modes = "uuid", "deny"

    truth = load_json(os.path.join(ROOT, "ground_truth.json"))["endpoints"]
    vuln = {k for k, v in truth.items() if v}
    n_endpoints = len(truth)
    base_url = f"http://localhost:{args.port}"
    rows = []
    os.makedirs(os.path.dirname(args.out), exist_ok=True)

    for id_mode in args.id_modes.split(","):
        regen_spec(id_mode)
        gold = load_json(os.path.join(API_DIR, "openapi.json"))
        conditions = [("baseline", "", 0, gold)]
        for dim in DIMENSIONS:
            if args.pilot and dim != "examples":
                continue
            spec, _ = degrade(gold, dim, 1.0, random.Random(0))
            conditions.append(("full_removal", dim, 1.0, spec))
        if not args.pilot:
            for level in range(1, 6):
                conditions.append(("ladder", "", level, ladder(gold, level)))
        for safe_mode in args.safe_modes.split(","):
            server = start_server(id_mode, safe_mode, args.port)
            try:
                if not wait_for_health(base_url):
                    sys.exit(f"testbed did not start on port {args.port}")
                for analysis, dim, level, spec in conditions:
                    name = f"{id_mode}_{safe_mode}_{analysis}_{dim or level}"
                    t0 = time.time()
                    wd = os.path.join(args.workdir, name)
                    flagged, error = run_restler(spec, wd, args.image, args.port,
                                                 use_examples=args.use_examples,
                                                 swap_users=args.swap_users)
                    if args.pilot:
                        print(f"  requested: {requested_paths(wd)[:6]}", flush=True)
                    flagged &= set(truth)  # score object endpoints only
                    documented = {f"GET {p}" for p in object_paths(spec)}
                    summary = {"detected_vulnerable": sorted(flagged),
                               "tested_endpoints": sorted(documented)}
                    recall, precision, fp, coverage = score(summary, vuln, n_endpoints)
                    rows.append({"id_mode": id_mode, "safe_mode": safe_mode, "analysis": analysis,
                                 "dimension": dim, "level": level, "tp": len(flagged & vuln),
                                 "fp": fp, "recall": round(recall, 3),
                                 "precision": "" if precision is None else round(precision, 3),
                                 "coverage": round(coverage, 3),
                                 "flagged": ";".join(sorted(flagged)), "error": error,
                                 "seconds": round(time.time() - t0, 1)})
                    print(f"{name:45} recall={recall:.3f} precision={rows[-1]['precision']!s:5} "
                          f"fp={fp} {error}", flush=True)
                    with open(args.out, "w", newline="", encoding="utf-8") as f:
                        w = csv.DictWriter(f, fieldnames=list(rows[0]))
                        w.writeheader()
                        w.writerows(rows)
            finally:
                stop_server(server)
    regen_spec("seq")
    print(f"\nWrote {len(rows)} rows to {args.out}")


if __name__ == "__main__":
    main()

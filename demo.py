"""One-command demonstration of the project.

    python demo.py            (pauses between the steps)
    python demo.py --no-pause

It starts the local testbed, runs the reference tester three times and explains
each result. It changes no result file. Needs Node.js, npm install in
target-api, and pip install -r requirements.txt.
"""
import argparse
import os
import random
import socket
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(ROOT, "experiment"), os.path.join(ROOT, "tester")]

import requests  # noqa: E402
import bola_tester as bt  # noqa: E402
from degrade_spec import degrade  # noqa: E402
from run_experiment import load_json, regen_spec, start_server, stop_server, wait_for_health  # noqa: E402

URL = "http://localhost:3000"


def show(title, spec, vulnerable, harvest):
    print("\n" + "=" * 70 + f"\n{title}\n" + "=" * 70)
    bt.HARVEST = harvest
    result = bt.scan(spec, URL)
    flagged = set(result["detected_vulnerable"])
    print(f"  Endpoints tested       : {len(result['tested_endpoints'])} of 24")
    print(f"  Real flaws found       : {len(flagged & vulnerable)} of {len(vulnerable)}")
    print(f"  Safe endpoints flagged : {len(flagged - vulnerable)} of {24 - len(vulnerable)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--no-pause", action="store_true")
    args = ap.parse_args()

    def pause():
        if not args.no_pause:
            input("\nPress Enter for the next step...")

    with socket.socket() as s:
        if s.connect_ex(("localhost", 3000)) == 0:
            sys.exit("Port 3000 is already in use. Close the other program first.")
    regen_spec("uuid")
    server = None
    try:
        spec = load_json(os.path.join(ROOT, "target-api", "openapi.json"))
        truth = load_json(os.path.join(ROOT, "ground_truth.json"))["endpoints"]
        vulnerable = {k for k, v in truth.items() if v}
        server = start_server("uuid", "deny")
        if not wait_for_health(URL):
            sys.exit("The testbed did not start. Run npm install in target-api first.")

        print("The testbed is running on this computer. It has 24 object endpoints.")
        print("12 of them have a BOLA flaw on purpose. All object ids are UUIDs.")

        print("\nWhat a BOLA flaw looks like:")
        alice = {"Authorization": "Bearer " + bt.login(URL, "alice", "alice123")}
        bob = {"Authorization": "Bearer " + bt.login(URL, "bob", "bob123")}
        owns = requests.get(URL + "/api/me", headers=bob, timeout=5).json()["owns"]
        for name, kind in (("orders", "vulnerable"), ("invoices", "safe")):
            r = requests.get(f"{URL}/api/{name}/{owns[name]}", headers=alice, timeout=5)
            print(f"  Alice asks for Bob's object at /api/{name} ({kind}): {r.status_code} {r.text}")
        pause()

        show("TEST 1. Complete specification", spec, vulnerable, False)
        print("  Meaning: with a complete specification, the tester finds every flaw.")
        pause()

        damaged, _ = degrade(spec, "examples", 1.0, random.Random(0))
        show("TEST 2. The example ids are removed. The API is unchanged", damaged, vulnerable, False)
        print("  Meaning: the flaws are still there, but the tester cannot guess a UUID.")
        print("  It reports no flaw, which gives false confidence.")
        pause()

        show("TEST 3. Same damaged file, but Bob's ids are collected first", damaged, vulnerable, True)
        print("  Meaning: a second account removes the cost of the missing example ids.")
    finally:
        if server:
            stop_server(server)
        regen_spec("seq")
    print("\nDone. The testbed is stopped and the files are back to their default state.")


if __name__ == "__main__":
    main()

"""
test_project.py - automated checks that the code does what the dissertation says.

Run from the project folder:
    pip install pytest
    python -m pytest tests -v

No server is needed. The degradation tests work on target-api/openapi.json (the
complete specification in seq mode). The tester tests replace the HTTP calls with
a fake server, so they check which ids the tester tries and when it flags.
"""
import copy
import json
import os
import random
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "experiment"))
sys.path.insert(0, os.path.join(ROOT, "tester"))

import degrade_spec as ds          # noqa: E402
import bola_tester as bt           # noqa: E402

with open(os.path.join(ROOT, "target-api", "openapi.json"), encoding="utf-8") as f:
    GOLD = json.load(f)
with open(os.path.join(ROOT, "ground_truth.json"), encoding="utf-8") as f:
    VULNERABLE = {k for k, v in json.load(f)["endpoints"].items() if v}

OBJECT_PATHS = ds.object_paths(GOLD)


# ---------------------------------------------------------------- helpers ----

def parts(op):
    """Split one GET operation into the five parts the experiment can remove."""
    params = copy.deepcopy(op.get("parameters"))
    param_examples = []
    for p in params or []:
        param_examples.append((p.pop("example", None),
                               (p.get("schema") or {}).pop("example", None)))
    responses = copy.deepcopy(op.get("responses", {}))
    response_bodies = {}
    for code, resp in responses.items():
        for mtype, mt in (resp.get("content") or {}).items():
            response_bodies[(code, mtype)] = (mt.pop("schema", None),
                                              mt.pop("example", None),
                                              mt.pop("examples", None))
    return {
        "examples": param_examples,
        "schema": response_bodies,
        "security": op.get("security"),
        "parameters": params,
        "rest": ({k: v for k, v in op.items()
                  if k not in ("parameters", "responses", "security")}, responses),
    }


def nothing_left(name, value):
    if name == "examples":
        return all(a is None and b is None for a, b in value)
    if name == "schema":
        return all(v == (None, None, None) for v in value.values())
    return value is None


# ------------------------------------------------- the degradation script ----

def test_testbed_has_24_object_endpoints_12_vulnerable():
    assert len(OBJECT_PATHS) == 24
    assert len([p for p in OBJECT_PATHS if f"GET {p}" in VULNERABLE]) == 12


@pytest.mark.parametrize("dim", ["examples", "schema", "security", "parameters"])
def test_each_dimension_removes_only_its_own_part(dim):
    damaged, chosen = ds.degrade(GOLD, dim, 1.0, random.Random(0))
    assert sorted(chosen) == sorted(OBJECT_PATHS)
    for path in OBJECT_PATHS:
        before = parts(GOLD["paths"][path]["get"])
        after = parts(damaged["paths"][path]["get"])
        assert not nothing_left(dim, before[dim]), f"{path}: {dim} missing in the gold spec"
        if dim == "parameters":
            # Removing the parameters block necessarily removes their examples too.
            assert after["parameters"] is None
        else:
            assert nothing_left(dim, after[dim]), f"{path}: {dim} was not removed"
        for other in ("examples", "schema", "security", "parameters", "rest"):
            if other == dim or (dim == "parameters" and other == "examples"):
                continue
            assert after[other] == before[other], f"{path}: removing {dim} changed {other}"


def test_examples_keeps_the_response_example_and_schema_removes_it():
    """The v4 fault (Appendix B.1): the response example must belong to schema."""
    path = OBJECT_PATHS[0]
    no_ex, _ = ds.degrade(GOLD, "examples", 1.0, random.Random(0))
    no_sc, _ = ds.degrade(GOLD, "schema", 1.0, random.Random(0))
    assert bt._owner_field_known(no_ex["paths"][path]["get"])
    assert not bt._owner_field_known(no_sc["paths"][path]["get"])


def test_endpoint_dimension_removes_only_the_chosen_paths():
    damaged, chosen = ds.degrade(GOLD, "endpoint", 0.5, random.Random(3))
    assert len(chosen) == 12
    for path in GOLD["paths"]:
        assert (path in damaged["paths"]) == (path not in chosen)
    for path in damaged["paths"]:
        assert damaged["paths"][path] == GOLD["paths"][path]


@pytest.mark.parametrize("fraction,count", [(0.0, 0), (0.25, 6), (0.5, 12), (0.75, 18), (1.0, 24)])
def test_fraction_damages_the_right_number_of_endpoints(fraction, count):
    _, chosen = ds.degrade(GOLD, "examples", fraction, random.Random(1))
    assert len(chosen) == count


def test_same_seed_gives_the_same_damage_and_the_gold_spec_is_untouched():
    snapshot = copy.deepcopy(GOLD)
    a, ca = ds.degrade(GOLD, "examples", 0.5, random.Random(7))
    b, cb = ds.degrade(GOLD, "examples", 0.5, random.Random(7))
    assert ca == cb and a == b
    assert GOLD == snapshot
    seen = {tuple(sorted(ds.degrade(GOLD, "examples", 0.5, random.Random(s))[1])) for s in range(10)}
    assert len(seen) > 1, "different seeds should pick different endpoints"


def test_biased_damage_hits_vulnerable_endpoints_first():
    _, chosen = ds.degrade(GOLD, "endpoint", 0.5, random.Random(0),
                           vulnerable_set=VULNERABLE, biased=True)
    assert all(f"GET {p}" in VULNERABLE for p in chosen)


def test_ladder_adds_one_dimension_per_level():
    assert ds.ladder(GOLD, 0) == GOLD
    for level in range(1, 6):
        prev = ds.ladder(GOLD, level - 1)
        expected, _ = ds.degrade(prev, ds.LADDER_ORDER[level - 1], 1.0, random.Random(0))
        assert ds.ladder(GOLD, level) == expected
    assert not ds.object_paths(ds.ladder(GOLD, 5))


def test_only_the_parameters_dimension_breaks_openapi_validity():
    validator = pytest.importorskip("openapi_spec_validator")
    validator.validate(GOLD)
    for dim in ("examples", "schema", "security", "endpoint"):
        validator.validate(ds.degrade(GOLD, dim, 1.0, random.Random(0))[0])
    with pytest.raises(Exception):
        validator.validate(ds.degrade(GOLD, "parameters", 1.0, random.Random(0))[0])


# --------------------------------------------------------------- the tester --

class FakeReply:
    def __init__(self, status, body=None):
        self.status_code = status
        self._body = body or {}

    def json(self):
        return self._body


class FakeServer:
    """Records every GET the tester sends and answers with a fixed rule."""

    def __init__(self, answer):
        self.answer = answer
        self.calls = []

    def get(self, url, headers=None, timeout=None):
        self.calls.append((url, dict(headers or {})))
        return self.answer(url, headers or {})

    def ids(self):
        return [url.rsplit("/", 1)[1] for url, _ in self.calls]


PATH = "/api/orders/{id}"          # vulnerable in the ground truth, bob's example id is 2
OWN_ID = 1                          # alice
BASE = "http://test"


def run(monkeypatch, op, answer, path=PATH, victim_ids=None):
    server = FakeServer(answer)
    monkeypatch.setattr(bt.requests, "get", server.get)
    outcome = bt.test_endpoint(BASE, path, op, "token-alice", OWN_ID, victim_ids)
    return outcome, server


def refuse(url, headers):
    return FakeReply(403)


def op_without(dim):
    damaged, _ = ds.degrade(GOLD, dim, 1.0, random.Random(0))
    return damaged["paths"][PATH]["get"]


def test_complete_spec_tries_the_example_id_only(monkeypatch):
    _, server = run(monkeypatch, GOLD["paths"][PATH]["get"], refuse)
    assert server.ids() == ["2"]


def test_without_examples_it_guesses_2_to_10(monkeypatch):
    _, server = run(monkeypatch, op_without("examples"), refuse)
    assert server.ids() == [str(i) for i in range(2, 11)]


def test_without_parameters_it_reads_the_path_and_guesses_2_to_5(monkeypatch):
    _, server = run(monkeypatch, op_without("parameters"), refuse)
    assert server.ids() == [str(i) for i in range(2, 6)]


def test_a_string_id_without_example_is_not_tested(monkeypatch):
    op = op_without("examples")
    op["parameters"][0]["schema"] = {"type": "string", "format": "uuid"}
    outcome, server = run(monkeypatch, op, refuse)
    assert server.calls == []
    assert outcome["tested"] is False and outcome["reported_vulnerable"] is False


def test_without_security_it_retries_with_its_token_after_401(monkeypatch):
    def answer(url, headers):
        return FakeReply(200, {"id": 2, "ownerId": 2}) if headers else FakeReply(401)
    outcome, server = run(monkeypatch, op_without("security"), answer)
    assert [bool(h) for _, h in server.calls] == [False, True]
    assert outcome["reported_vulnerable"] is True


def test_with_owner_field_it_flags_only_another_users_object(monkeypatch):
    op = GOLD["paths"][PATH]["get"]
    leak, _ = run(monkeypatch, op, lambda u, h: FakeReply(200, {"id": 2, "ownerId": 2}))
    own, _ = run(monkeypatch, op, lambda u, h: FakeReply(200, {"id": 7, "ownerId": OWN_ID}))
    assert leak["reported_vulnerable"] is True
    assert own["reported_vulnerable"] is False


def test_without_schema_any_200_counts_as_a_leak(monkeypatch):
    outcome, _ = run(monkeypatch, op_without("schema"),
                     lambda u, h: FakeReply(200, {"id": 7, "ownerId": OWN_ID}))
    assert outcome["reported_vulnerable"] is True      # the owndata false positive


def test_harvested_id_is_used_when_no_example_is_documented(monkeypatch):
    _, server = run(monkeypatch, op_without("examples"), refuse, victim_ids={"orders": 17})
    assert server.ids() == ["17"]
    _, server = run(monkeypatch, GOLD["paths"][PATH]["get"], refuse, victim_ids={"orders": 17})
    assert server.ids() == ["2"]                        # a documented example still comes first

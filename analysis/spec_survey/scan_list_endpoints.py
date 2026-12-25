"""Extension F: how often does a public specification document the list endpoint
that goes with an object endpoint?

For every object endpoint found by scan_public_specs.py (GET on a path ending in
a {placeholder}), this checks whether the parent path also has a GET operation,
for example GET /users for GET /users/{id}. A tester that collects ids through a
second account, such as AuthProbe, needs that endpoint.

    python analysis/spec_survey/scan_list_endpoints.py od analysis/spec_survey/spec_list.txt results/extension/public_spec_survey_lists.csv
"""
import csv
import os
import re
import sys
from multiprocessing import Pool

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scan_public_specs import L, res  # noqa: E402

ITEM = re.compile(r'\{[^}]+\}/?$')


def norm(path):
    """Ignore placeholder names and a trailing slash when comparing paths."""
    return re.sub(r'\{[^}]*\}', '{}', path).rstrip('/')


def list_shape(spec, op):
    """array, object, or unknown: the top level of the list endpoint's 200 reply."""
    resp = op.get('responses') or {}
    ok = next((res(spec, resp[c]) for c in ('200', 200, '2XX', '2xx') if c in resp), None)
    if not ok:
        return 'unknown'
    schema = ok.get('schema')
    if 'openapi' in spec:
        schema = next((m['schema'] for m in (ok.get('content') or {}).values()
                       if isinstance(m, dict) and m.get('schema')), None)
    s = res(spec, schema) if schema else {}
    if s.get('type') == 'array' or 'items' in s:
        return 'array'
    if s.get('type') == 'object' or any(k in s for k in ('properties', 'allOf', 'oneOf', 'anyOf')):
        return 'object'
    return 'unknown'


def one(job):
    root, name = job
    try:
        with open(os.path.join(root, name), 'rb') as f:
            spec = yaml.load(f, Loader=L)
        paths = spec['paths']
        gets = {norm(p): res(spec, res(spec, i).get('get')) for p, i in paths.items()
                if isinstance(p, str) and 'get' in res(spec, i)}
        rows = []
        for p, i in paths.items():
            if not isinstance(p, str) or not ITEM.search(p) or 'get' not in res(spec, i):
                continue
            head, _, last = p.rstrip('/').rpartition('/')
            whole = bool(re.fullmatch(r'\{[^}]+\}', last)) and head != ''
            op = gets.get(norm(head)) if whole else None
            rows.append(dict(spec=name, path=p, list_documented=op is not None,
                             parent_needs_id='{' in head,
                             list_shape=list_shape(spec, op) if op is not None else ''))
        return rows
    except Exception:
        return None


if __name__ == '__main__':
    root, listfile, out = sys.argv[1:4]
    jobs = [(root, n) for n in open(listfile).read().splitlines()]
    with Pool() as pool:
        done = pool.map(one, jobs, chunksize=8)
    rows = [r for d in done if d for r in d]
    with open(out, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    n = len(rows)
    doc = [r for r in rows if r['list_documented']]
    top = [r for r in doc if not r['parent_needs_id']]
    print('specs parsed', sum(d is not None for d in done), 'object endpoints', n)
    print('list endpoint documented', len(doc), round(100 * len(doc) / n, 1))
    print('and the list path needs no other id', len(top), round(100 * len(top) / n, 1))
    print('of those, plain array reply', sum(r['list_shape'] == 'array' for r in top),
          'object', sum(r['list_shape'] == 'object' for r in top),
          'unknown', sum(r['list_shape'] == 'unknown' for r in top))

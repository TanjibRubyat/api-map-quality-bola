"""Hand check of the owner-field name matching in the public specification survey.

Picks 50 of the endpoints that scan_public_specs.py marked as having an owner-like
field (seed 20261213) and lists, for each one, which response fields matched and
how the specification describes them, so that a person can judge each match.

Run from the project folder, after the survey commands in README.md (needs od/):
    python analysis/spec_survey/check_owner_sample.py
Writes results/extension/owner_check_fields.csv. The verdicts made by hand are in
analysis/spec_survey/owner_check_sample.csv.
"""
import csv, random, re
import yaml
try:
    from yaml import CSafeLoader as L
except ImportError:
    from yaml import SafeLoader as L

SEED, N = 20261213, 50
SURVEY = "results/extension/public_spec_survey_endpoints.csv"
OUT = "results/extension/owner_check_fields.csv"
OWNER = re.compile(r'^(owner|owner_?id|user_?id|account_?id|customer_?id|created_?by|creator|creator_?id|author|author_?id|tenant_?id|member_?id|profile_?id|organization_?id|org_?id)$', re.I)


def res(spec, o, depth=0, name=None):
    while isinstance(o, dict) and '$ref' in o and depth < 20:
        r = o['$ref']
        if not isinstance(r, str) or not r.startswith('#/'):
            return {}, name
        name = r.split('/')[-1]
        cur = spec
        for k in r[2:].split('/'):
            k = k.replace('~1', '/').replace('~0', '~')
            if isinstance(cur, dict) and k in cur:
                cur = cur[k]
            else:
                return {}, name
        o = cur
        depth += 1
    return (o if isinstance(o, dict) else {}), name


def props(spec, s, depth=0, seen=None, parent='(response)'):
    """Same walk as scan_public_specs.props, but keeps where each field sits."""
    seen = seen or set()
    s, nm = res(spec, s)
    parent = nm or parent
    if not s or depth > 4 or id(s) in seen:
        return []
    seen.add(id(s))
    out = []
    for k, v in (s.get('properties') or {}).items():
        vv, vn = res(spec, v)
        desc = (vv.get('description') or v.get('description') or '').strip().replace('\n', ' ')[:160]
        out.append((k, parent, depth, desc))
        if depth < 1:
            out += props(spec, v, depth + 1, seen, parent + '.' + k)
    for comb in ('allOf', 'oneOf', 'anyOf'):
        for x in s.get(comb) or []:
            out += props(spec, x, depth + 1, seen, parent)
    if s.get('type') == 'array' or 'items' in s:
        out += props(spec, s.get('items'), depth + 1, seen, parent + '[]')
    return out


def main():
    rows = [r for r in csv.DictReader(open(SURVEY)) if r['owner_field'] == 'True']
    sample = random.Random(SEED).sample(rows, N)
    out = []
    for no, e in enumerate(sample, 1):
        spec = yaml.load(open('od/' + e['spec'], 'rb'), Loader=L)
        v3 = 'openapi' in spec
        item, _ = res(spec, spec['paths'][e['path']])
        op, _ = res(spec, item['get'])
        resp = op.get('responses') or {}
        ok = None
        for c in ('200', '201', '2XX', '2xx', 200, 201):
            if c in resp:
                ok, _ = res(spec, resp[c])
                break
        rs = None
        if ok:
            if v3:
                for m in (ok.get('content') or {}).values():
                    if isinstance(m, dict) and m.get('schema'):
                        rs = m['schema']
                        break
            else:
                rs = ok.get('schema')
        matched = [p for p in props(spec, rs) if OWNER.match(p[0])]
        out.append(dict(no=no, spec=e['spec'], path=e['path'],
                        matched=' | '.join(f"{m[0]} in {m[1]}: {m[3]}" for m in matched)))
    with open(OUT, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    print('wrote', len(out), 'rows to', OUT)


if __name__ == '__main__':
    main()

"""Extension A, second step: apply the reference tester's id rules to the survey.

For every real object endpoint in the public specification survey, this works
out where the reference tester would get an id from, using the same order as
tester/bola_tester.py: a documented example, then a guess if the id is typed as
an integer or has no type, otherwise nothing. It also counts the endpoints whose
list endpoint is documented, where a tester with a second account could collect
ids. It reads the survey files only and sends no request.

    python analysis/spec_survey/apply_tester_rules.py
"""
import csv
import os
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EXT = os.path.join(ROOT, 'results', 'extension')


def read(name):
    with open(os.path.join(EXT, name), newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def source(row):
    if row['example'] == 'True':
        return 'example'
    if row['id_type'] == 'integer':
        return 'guess'
    if row['id_type'] in ('', 'None', 'none', 'undocumented'):
        return 'guess'
    return 'none'


def main():
    lists = {(r['spec'], r['path']): r for r in read('public_spec_survey_lists.csv')}
    rows = []
    for r in read('public_spec_survey_endpoints.csv'):
        li = lists[(r['spec'], r['path'])]
        rows.append({'spec': r['spec'], 'path': r['path'], 'id_source': source(r),
                     'list_documented': li['list_documented'],
                     'list_needs_no_other_id': str(li['list_documented'] == 'True'
                                                   and li['parent_needs_id'] == 'False'),
                     'owner_field': r['owner_field']})
    groups = {'all': rows, 'without Microsoft Graph':
              [r for r in rows if 'microsoft.com/graph' not in r['spec']]}
    tests = {
        'documented example': lambda r: r['id_source'] == 'example',
        'must guess': lambda r: r['id_source'] == 'guess',
        'no id to try': lambda r: r['id_source'] == 'none',
        'no id to try, list documented': lambda r: r['id_source'] == 'none' and r['list_documented'] == 'True',
        'no id to try, no list documented': lambda r: r['id_source'] == 'none' and r['list_documented'] != 'True',
        'example and owner field': lambda r: r['id_source'] == 'example' and r['owner_field'] == 'True',
        'id source and owner field': lambda r: r['id_source'] != 'none' and r['owner_field'] == 'True',
        'list needs no other id': lambda r: r['list_needs_no_other_id'] == 'True',
    }
    out = []
    for g, rs in groups.items():
        by = defaultdict(list)
        for r in rs:
            by[r['spec']].append(r)
        for t, f in tests.items():
            n = sum(map(f, rs))
            out.append({'group': g, 'condition': t, 'endpoints': n, 'of': len(rs),
                        'percent': round(100 * n / len(rs), 1),
                        'mean_percent_per_spec': round(100 * sum(sum(map(f, v)) / len(v)
                                                                 for v in by.values()) / len(by), 1)})
            print(out[-1])
    with open(os.path.join(EXT, 'public_spec_survey_tester_rules.csv'), 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)


if __name__ == '__main__':
    main()

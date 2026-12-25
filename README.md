# Incomplete OpenAPI specifications and BOLA detection

Code, data and results for the MSc dissertation *The Impact of OpenAPI
Specification Quality on Automated Detection of Broken Object Level
Authorization (BOLA)* (London Metropolitan University, CT7P01).

The project measures how much automated BOLA detection falls when parts of an
API's OpenAPI specification are missing. A local testbed with a known ground
truth (24 object endpoints, 12 of them vulnerable) is tested with a damaged copy
of its own specification, and every run is scored for recall, precision,
false-positive rate and coverage.

## Responsible use

> The target API is **insecure on purpose**. Run it only on your own machine and
> never expose it to a network.
>
> **Use this tester only on systems you own or have written permission to
> test.** Using it against any other system is unauthorised access and is
> illegal in the UK under the Computer Misuse Act 1990. The tester sends only
> GET requests and never changes or deletes data.

## Repository layout

```
target-api/                Deliberately vulnerable Node.js/Express testbed
  server.js                  Entry point (port 3000)
  src/config/resources.js    The 24 resources, every second one vulnerable, and the id modes
  src/controllers/           Login, /api/me, and the get-by-id logic with the ownership check
  scripts/gen_meta.js        Writes the complete openapi.json and ground_truth.json for an id mode
  openapi.json               The complete specification (seq id mode)
  openapi_akto.json          The same specification with the server URL set to
                             host.docker.internal:3001, used for an early attempt to
                             import the testbed into Akto (not used in the results)
ground_truth.json          Which endpoints are really vulnerable
tester/bola_tester.py      The reference tester (specification-driven, GET only)
tests/test_project.py      24 automated tests of the degradation script and the tester
experiment/
  degrade_spec.py            Removes one dimension (examples, schema, security, parameters, endpoint)
  run_experiment.py          The main experiment; starts and stops the testbed itself
  analyse_results.py         Spearman trend tests and the separability test
  plot_results.py            Draws the three figures
  run_restler.py             Extension C: Microsoft RESTler on the same specifications
  real_api/                  Extension E: the same check on two real APIs, Langflow and Gitea
analysis/
  validate_specs.py          Checks every damaged specification with openapi-spec-validator
  spec_survey/               Extension A: survey of 2,632 public specifications, and the
                             hand check of 50 owner-like fields
results/
  experiment_results.csv     Main results, averaged, with 95% confidence intervals
  experiment_trials.csv      Every individual run of the main experiment
  figure_*.png               The figures used in the dissertation
  spec_validity.csv          One row per damaged specification: valid OpenAPI or not
  extension/                 Results of extensions A to D (see its README.md)
  real_api/                  Results of Extension E
restler_runs/              RESTler logs and compiled grammars from the default run (Extension C)
restler_pilot/             RESTler pilot with its example setting switched on; its
                           Compile/grammar.py is the source of Listing B.1
```

`restler_examples_runs/` and `restler_swapped_runs/` are not tracked. They are
recreated by the commands below.

## Requirements

- Node.js 18 or newer, with npm
- Python 3.9 or newer
- Docker Desktop, only for the RESTler comparison and the real-API check
- Git Bash or another Unix shell, only for the public specification survey

```
cd target-api
npm install
cd ..
pip install -r requirements.txt
```

## Reproducing the main experiment

The final results were frozen on 10 November 2026 at the tag `final-results`
(commit ebcf132). Everything is deterministic: random choices use fixed seeds,
so a rerun gives identical CSV files.

```
cd experiment
python run_experiment.py --trials 10
python plot_results.py
python analyse_results.py
cd ..
```

This runs all 1,764 runs (three id modes, two safe modes, the sweep, the ladder
and the biased condition) and overwrites `results/experiment_*.csv` and the
figures. To compare a rerun with the frozen results, run it in a fresh clone and
check `git diff --stat`.

Two settings of the testbed are chosen through environment variables, which the
runner sets by itself:

- `ID_MODE`: `seq` (alice 1, bob 2), `spread` (bob's ids spread over 2 to 20) or
  `uuid` (unguessable ids).
- `SAFE_MODE`: `deny` (safe endpoints reply 403) or `owndata` (safe endpoints
  reply 200 with the caller's own object).

## Automated tests

Twenty-four tests in `tests/test_project.py` check that each dimension removes
only its own part of the specification, that seeds reproduce the same damage,
and that the tester tries ids in the documented order. No server is needed.

```
pip install pytest
python -m pytest tests -v
```

## Extensions

These five extensions were added after the `final-results` tag and do not change the frozen
results. Commands are run from the project folder. In PowerShell, set an
environment variable with `$env:NAME="1"` and remove it afterwards with
`Remove-Item Env:NAME`.

| Extension | Command | Output |
| --- | --- | --- |
| A. Public specification survey | see `analysis/spec_survey/README.md` | `results/extension/public_spec_survey_*.csv` |
| A. List endpoints in the survey | see `analysis/spec_survey/scan_list_endpoints.py` (needs the survey clone) | `results/extension/public_spec_survey_lists.csv` |
| A. Tester rules applied to the survey | `python analysis/spec_survey/apply_tester_rules.py` | `results/extension/public_spec_survey_tester_rules.csv` |
| A. Hand check of owner fields | `python analysis/spec_survey/check_owner_sample.py` | `results/extension/owner_check_fields.csv`; verdicts in `analysis/spec_survey/owner_check_sample.csv` |
| B. Owner-field inference | `OWNER_INFERENCE=1 python experiment/run_experiment.py --safe-modes owndata --out results/extension/owner_inference_results.csv` | `results/extension/owner_inference_*.csv` |
| C. RESTler comparison | `python experiment/run_restler.py` (also `--use-examples`, `--swap-users`) | `results/extension/restler_*.csv` |
| D. Id collection with a second account | `HARVEST=1 python experiment/run_experiment.py --out results/extension/harvest_results.csv` | `results/extension/harvest_*.csv` |
| E. Check on two real APIs | `python experiment/real_api/run_langflow.py --version 1.5.0` and `python experiment/real_api/run_gitea.py --version 1.27.2`, then the fixed versions 1.5.1 and 1.27.3 (setup in `experiment/real_api/README.md`) | `results/real_api/*.csv` |
| Validity of damaged specifications | `python analysis/validate_specs.py` | `results/spec_validity.csv` |

RESTler needs Docker and the RESTler image built once:

```
git clone https://github.com/microsoft/restler-fuzzer.git
cd restler-fuzzer
docker build -t restler .
```

## Main findings

- A missing endpoint is never tested, so recall falls to 0.
- The cost of missing example ids and a missing parameters block depends on how
  guessable the ids are. With every one removed, recall is 1.0 with seq ids,
  0.583 and 0.333 with spread ids, and 0 with UUIDs.
- A missing response schema leaves recall unchanged but lowers precision to 0.5
  when safe endpoints return the caller's own object.
- A missing security requirement costs nothing, because the tester reuses its
  token after a 401 reply.
- With id collection through a second account (Extension D), missing examples
  and parameters cost nothing in any id mode.
- Removing the parameters block makes a specification invalid OpenAPI, which is
  rare in practice (99.9% of public object endpoints document their id).

The tester's modelling assumptions, which shape these results, are listed in
Section 4.6 of the dissertation.

## Notes on the numbers

- Points where the tester flagged nothing leave precision blank, because
  precision is undefined there.
- Damage of 0% and 100% is deterministic and runs once. Damage of 25%, 50% and
  75% runs ten times with seeds 0 to 9.
- The runner restores the default `seq` specification when it finishes.

## Test accounts

- alice / alice123 (attacker)
- bob / bob123 (victim)

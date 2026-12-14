# Extension results (added after the final-results tag)

These files do not change the frozen results in results/experiment_*.csv.
Commands are run from the project folder.

- public_spec_survey_*.csv: Extension A, the survey of 2,632 public
  specifications. See analysis/spec_survey/README.md.
- owner_check_fields.csv (not tracked, needs the survey clone): the fields
  behind the hand check of 50 owner-like matches. The verdicts made by hand are
  in analysis/spec_survey/owner_check_sample.csv.
      python analysis/spec_survey/check_owner_sample.py
- owner_inference_*.csv: Extension B, the same experiment in owndata mode, run
  with OWNER_INFERENCE=1 so the tester looks for its own user id in replies when
  the map documents no owner field.
      OWNER_INFERENCE=1 python experiment/run_experiment.py --safe-modes owndata --out results/extension/owner_inference_results.csv
- restler_results.csv: Extension C, Microsoft RESTler's namespace checker on the
  same specifications (66 deterministic conditions).
      python experiment/run_restler.py
- restler_examples_results.csv: the same 66 conditions with RESTler's
  UsePathExamples setting switched on.
      python experiment/run_restler.py --use-examples
- restler_swapped_results.csv: the same 66 conditions with alice sending the
  first request and bob replaying it.
      python experiment/run_restler.py --swap-users
  The three RESTler files give the same result in every row. Only the
  "seconds" column, the time each run took, differs.
- harvest_*.csv: Extension D, the same experiment run with HARVEST=1, so the
  tester also logs in as bob, collects his object ids from /api/me, and uses
  them when the map gives no example id.
      HARVEST=1 python experiment/run_experiment.py --out results/extension/harvest_results.csv

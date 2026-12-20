# Run Files

A run lives in `.daily-dev/optimize/<slug>/`, next to its branch `optimize/<slug>`. Together they survive a compaction or a new session. A fresh start moves every file of the old run, all but `archive/` itself, into `archive/<timestamp>/` in this folder, with the UTC timestamp (`YYYYMMDDTHHMMSSZ`) of the archived branch `optimize-archive/<slug>/archived-<timestamp>`.

## spec.yaml

```yaml
metric:
  name: build_seconds            # what the number is
  direction: lower               # lower or higher is better
  target: 40                     # optional: stop once reached
  objectives:                    # optional: further required numbers a kept change must not worsen
    - name: peak_rss_mb
      direction: lower
      max_regression: 5          # the most it may worsen, in its units; 0 when it must not worsen at all
      target: 300                # optional: the run is done only when every target is reached
measure:
  command: ./scripts/time-build.sh   # prints the number, alone or as {"value": N}; with objectives, {"value": N, "objectives": {"<name>": N}}
  runs: 3                        # times per measurement; at least 3
  timeout_seconds: 600           # a run past this is stopped and recorded as a timeout
  smoke_command: ./scripts/time-build.sh --smoke   # optional: a fast check that the candidate runs at all
  ladder:                        # optional, for a measurement that costs minutes
    abort_if_worse_by: 4         # in the metric's units: one paired sample this much worse ends the experiment
  exemplars:                     # optional, for a metric that scores outputs: outputs of known quality
    command: ./scripts/score-outputs.sh   # scores the stored outputs in the folder given as its argument: {"scores": {"<file>": N}}; not needed in judge mode
    good: evals/known-good/
    bad: evals/known-bad/
  holdout_command: ./scripts/time-build.sh --holdout   # optional (required in judge mode): the same shape over cases the selection command never reads
  per_case: true                 # optional: the command also prints {"cases": {"<id>": "pass" | "fail"}}
  shared_state:                  # state a run can change or another process holds, each with its mitigation
    - "dev.sqlite3: every run starts from a fresh copy of fixtures/dev.sqlite3"
gates:                           # cheap checks that must pass before measuring
  - npm test
scope:
  mutable: [src/build/, webpack.config.js]
  immutable: [scripts/time-build.sh, test/]   # the harness and the tests never change
constraints:                     # what a kept change must not break, in plain words
  - output bundles keep the same content
stop:
  max_experiments: 4             # a sensible default for a first run
  plateau: 2                     # stop after this many inconclusive or worse results in a row
  active_hours: 1                # time spent running experiments, summed from the log lines' seconds
  wall_hours: 1                  # backstop since the approval, pauses included; at least active_hours
```

A judge-mode run adds a `judge` section; [judge-mode.md](judge-mode.md) defines it.

## baseline.json

Every run's value, the median, the spread (highest minus lowest), the smallest gain the run treats as real (never less than the spread), the starting commit, and the starting branch. With objectives, each objective's values and median. The few worst cases or the worst run, with what went wrong, as `worst_cases`. The result of the harness checks: the shortcut, and the exemplars when the spec names them. After Step 3, the approval: `{"spec_sha256": "<digest of spec.yaml>", "approved_at": "<time>"}`, which holds only while the digest still matches `spec.yaml`; the caps live in the spec, so the digest covers them. With a holdout, the holdout's values, median, and spread as well. With `per_case`, the per-case map of the baseline's last run. In judge mode, also the items scored so far, and the calibration: the agreement with the user's scores and the number of items compared, or the user's waiver.

## log.jsonl

One line per experiment, appended after the experiment is decided and, for a kept change, committed; read the line back before reporting the result:

```json
{"n": 1, "hypothesis": "cache the parsed config between builds", "expected": "-5 to -10 s", "files": ["src/build/config.js"], "gates": "pass", "reference_values": [44.9, 45.3, 45.0], "values": [41.2, 40.8, 41.5], "median": 41.2, "objectives": {"peak_rss_mb": {"median": 302, "reference_median": 300}}, "holdout": {"values": [38.0, 38.4, 37.9], "median": 38.0}, "regressions": [], "worst_cases": [], "verdict": "kept", "commit": "a1b2c3d", "seconds": 412, "note": ""}
```

`reference_values` are the runs of the last kept commit, alternated with the candidate's `values`; an experiment the ladder ended early has one value of each. `objectives` is present only when the spec has them, and `worst_cases` lists the few worst cases or the worst run of this candidate with what went wrong. `holdout` is present only when the holdout was measured for this experiment. `regressions` lists the cases the paired reference passed and this candidate fails, and is present only with `per_case`. `seconds` is the experiment's duration. A judge-mode line adds `scored_items`, the items judged for this experiment, and on instruction text `move`, the named move the hypothesis made. `verdict` is one of `kept`, `inconclusive` (the change is inside the spread), `worse` (the metric lost, an objective worsened past its `max_regression`, or the ladder's abort bound was hit), `gate-failed` (a gate, the smoke check, or a degenerate check failed), `timeout` (a run passed `timeout_seconds` again after one rerun; no evidence either way about the candidate), `deferred` (it needs a dependency the user did not approve), `holdout-failed` (the holdout did not confirm the gain), `error` (judges could not be dispatched; unmeasured, never the best and never compared for a keep), or `rejected` (it scored by skipping work, broke a constraint, or touched files outside the mutable scope; `note` names the check the harness lacks).

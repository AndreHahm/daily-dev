# Run Files

A run lives in `.daily-dev/optimize/<slug>/`, next to its branch `optimize/<slug>`. Together they survive a compaction or a new session.

## spec.yaml

```yaml
metric:
  name: build_seconds            # what the number is
  direction: lower               # lower or higher is better
  target: 40                     # optional: stop once reached
measure:
  command: ./scripts/time-build.sh   # prints the number, alone or as {"value": N}
  runs: 3                        # times per measurement; at least 3
  holdout_command: ./scripts/time-build.sh --holdout   # optional (required in judge mode): the same shape over cases the selection command never reads
  per_case: true                 # optional: the command also prints {"cases": {"<id>": "pass" | "fail"}}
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
```

A judge-mode run adds a `judge` section; [judge-mode.md](judge-mode.md) defines it.

## baseline.json

Every run's value, the median, the spread (highest minus lowest), the smallest gain the run treats as real (never less than the spread), the starting commit, and the starting branch. With a holdout, the holdout's values, median, and spread as well. With `per_case`, the per-case map of the baseline's last run. In judge mode, also the items scored so far, and the calibration: the agreement with the user's scores and the number of items compared, or the user's waiver.

## log.jsonl

One line per experiment, appended after the experiment is decided and, for a kept change, committed; read the line back before reporting the result:

```json
{"n": 1, "hypothesis": "cache the parsed config between builds", "expected": "-5 to -10 s", "files": ["src/build/config.js"], "gates": "pass", "values": [41.2, 40.8, 41.5], "median": 41.2, "holdout": {"values": [38.0, 38.4, 37.9], "median": 38.0}, "regressions": [], "verdict": "kept", "commit": "a1b2c3d", "note": ""}
```

`holdout` is present only when the holdout was measured for this experiment. `regressions` lists the cases the current baseline passed and this candidate fails, and is present only with `per_case`. A judge-mode line adds `scored_items`, the items judged for this experiment. `verdict` is one of `kept`, `inconclusive` (the change is inside the spread), `worse`, `gate-failed` (a gate or a degenerate check failed), `holdout-failed` (the holdout did not confirm the gain), or `rejected` (it scored by skipping work, broke a constraint, or touched files outside the mutable scope; `note` names the check the harness lacks).

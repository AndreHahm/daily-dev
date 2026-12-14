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

## baseline.json

Every run's value, the median, the spread (highest minus lowest), the smallest gain the run treats as real (never less than the spread), the starting commit, and the starting branch.

## log.jsonl

One line per experiment, appended after the experiment is decided and, for a kept change, committed; read the line back before reporting the result:

```json
{"n": 1, "hypothesis": "cache the parsed config between builds", "expected": "-5 to -10 s", "files": ["src/build/config.js"], "gates": "pass", "values": [41.2, 40.8, 41.5], "median": 41.2, "verdict": "kept", "commit": "a1b2c3d", "note": ""}
```

`verdict` is one of `kept`, `inconclusive` (the change is inside the spread), `worse`, `gate-failed`, or `rejected` (it scored by skipping work, broke a constraint, or touched files outside the mutable scope; `note` names the check the harness lacks).

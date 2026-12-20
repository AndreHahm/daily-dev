# Judge Mode

Judge mode is for a target whose quality needs judgment: output quality, relevance, readability, how well instruction text works. It runs only when the user chose it. A plain number would optimize a proxy here, so a candidate is scored in three tiers, cheapest first:

1. **Degenerate checks**: cheap conditions on the produced outputs that reject a candidate outright, such as an empty output, every item in one group, or an output copied from the input. When one fails, the candidate is `gate-failed` and is never judged.
2. **The judge**: a model scores a sample of outputs against the rubric, one score and one piece of feedback per item. The mean score is the metric the loop improves.
3. **Diagnostics**: counts, lengths, timings, and distributions, logged to explain why a score moved and never used to keep or reject.

## Independence

A judge pass runs in a separate agent from the one that wrote the hypothesis and ran the experiment, and sees no other judge's results, because that independence is what makes its scores usable for a keep or an undo. When the dispatch exposes a sampling setting, use its most deterministic value, so an item scores the same on a repeat call. When no separate agent can be dispatched, never score inline, since an agent grading its own experiment is not a measurement: record the measurement as `error` (judges cannot be dispatched), skip judging as for a failed degenerate check, still write the log line, never let it become the best or enter the keep comparison (it is unmeasured, not poorly scored), stop the experiments, and report the blocker. A baseline with an `error` goes to Step 3 with only adjusting or stopping offered.

## The spec

Judge mode adds a `judge` section to `spec.yaml` and changes what the measurement command prints:

```yaml
metric:
  name: judge_score
  direction: higher
measure:
  command: ./scripts/run-cases.sh evals/cases.jsonl      # runs the target on every selection case
  holdout_command: ./scripts/run-cases.sh evals/holdout.jsonl   # required in judge mode
  runs: 3                        # every run is scored again, so the judge's own noise is measured
judge:
  rubric: |
    Rate the answer 1-5:
    - 5: correct, complete, and directly usable
    - 4: correct with a minor gap
    - 3: partly correct or needs editing before use
    - 2: mostly wrong or off-topic
    - 1: wrong, empty, or harmful
  pass_score: 4                  # an item scoring at least this counts as a pass in the per-case map
  checks:                        # degenerate checks over the command's "checks" output
    - empty_outputs == 0
  max_scored_items: 400          # spend cap: items judged over the whole run, baseline, holdout, and calibration included
  calibration:
    labels: .daily-dev/optimize/<slug>/labels.jsonl   # the user's scores, written during Step 2
    min_agreement: 0.8
scope:
  immutable: [scripts/run-cases.sh, evals/]   # the harness, the cases, and the rubric never change
```

The command prints one JSON object: `items` (each with an `id` and the `output` to judge), `checks` (the values the degenerate checks read), and `diagnostics`. The rubric has a concrete description for every level, is specific enough that two judges would give the same score, does not assume that more or longer is better, and asks for feedback on each item: what is wrong and what would fix it.

## The eval set

The cases are what the run keeps; the candidate text or code is replaced by every experiment.

- Build the cases from failures the user has seen, not from what is convenient to score. Group the failures by kind and cover each kind several times, so a kind can appear both in the selection cases and in the holdout. Ten to twenty cases are enough to start; a judge becomes trustworthy at about fifty to a hundred labeled items.
- The holdout is a separate case file that shares no case with the selection file. The loop confirms a keep against it but never chooses a hypothesis from it: compute its result from the judge's scores alone and never open its feedback or outputs, so nothing from it reaches a hypothesis. An experiment recorded `holdout-failed` counts as inconclusive for the stop rules that count experiments without a gain.
- Every behavior that must survive the run needs a case that fails without it. The loop keeps what moves the score and drops what does not, so a behavior with no failing case may be weakened or removed.
- The cases are fixed for the run and listed in `scope.immutable`. Changing them is a new run with a new baseline.

## Instruction text as the target

When the mutable scope is instructions a model runs under (a skill, an agent-instructions file, a system prompt, a tool description), collect the recorded failures before writing any case: for each, the input, what was wanted, what went wrong, and the output, from issues, logs, transcripts, or the user. Build the cases from them. Five to ten recorded failures are the floor: with fewer, the text is not worth optimizing yet, so collect more failures instead of running the loop. With none recorded, ask the user for them before Step 2 instead of inventing cases, because invented cases measure what was easy to write rather than how the text fails in use; when no user can be asked, stop before Step 2 and report that the run needs recorded failures. The command runs every case under the model the text will run under in use, and that model does not change during the run. The model that writes the candidates may be stronger. Never let the harness score under the model that writes the candidates.

Each hypothesis on instruction text is a named move, recorded as the log line's `move`, so exhausted moves show: `examples` (add examples drawn from failing cases), `bootstrap` (examples from the model's own good outputs), `rewrite` (rewrite the failing section from the failure themes as a condition), `shorten`, `restructure` (order, merge, or split), `decompose` (a caller plus a reference loaded at the point of use), or `vote` (several outputs picked by a stated rule). Length counts only when it is measured: when shorter text matters, list `prompt_tokens` under `metric.objectives`, with `max_regression: 0` to forbid growth, or log it as a diagnostic; otherwise do not penalize length by hand.

## Calibration against the user

The user's scores are worth comparing only while the user has not seen the judge's. Before any judge score is shown to the user, the baseline mean included, ask the user to score about ten baseline outputs:

- State the rubric's scale once. Then show the outputs two or three to a message, numbered and quoted in full, and ask for a score per number and, if they like, a few words on why. Accept any reply shape and ask again only about what could not be read. Do not ask for these scores through a picker.
- Write each score to the labels file, then compare with the judge's scores for the same items, which already exist, at no extra judge cost. Agreement is the share of items whose two scores differ by at most one point.
- Report the agreement and the clearest disagreements, and only then any judge score. Agreement below `min_agreement` means the rubric needs work before it is worth optimizing against; the fix is an adjusted rubric and a new baseline.
- When the user has a labeled sample already, name it in `calibration.labels` and compare against it instead. When the user declines to score, record the waiver; the confirmation then states plainly that the scores come from an automated reviewer nobody has compared with the user's taste, so a gain is worth a look at real outputs before it is trusted.

## Spend

Each judge pass scores every item it is given, so count items: before every judge call, add the items it will score to those already scored, and when the sum would pass `max_scored_items`, stop with that rule instead of making the call. One experiment costs `runs` passes over the selection cases for the candidate and as many for the last kept commit it alternates with, plus the same over the holdout when it is a would-be keep; an experiment the ladder ends early costs one pass of each. The final comparison in the report costs `runs` passes each for the starting and the final commit, over the selection cases and over the holdout, so reserve that cost from the start: before every experiment, add its full cost and the reserve to the items already scored, and when the sum would pass `max_scored_items`, stop with that rule instead of starting it. Show the per-experiment estimate and the reserve against the cap before the experiments start.

## Reading the score

- A perfect score on the selection cases means the cases no longer separate candidates. Stop as if the target were reached, and recommend harder cases for the next run; do not tighten the rubric or add cases inside this run.
- A real gain lost to noise on a small case set is a reason to add cases or runs in a new run, not to accept a gain inside the spread.
- Hypotheses come from the feedback on the selection items: group the recurring feedback by what is wrong and target the largest group. When one section keeps absorbing a fix per failing case, rewrite that section around the condition the cases share.

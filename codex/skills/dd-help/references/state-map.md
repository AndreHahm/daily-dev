# State Map

## Where the Work Stands

Read the signals top to bottom and stop at the first that fits. Each row names the usual next skill; the user's stated goal wins over this table, so adjust the row to it.

| Signal | Usual next skill |
|---|---|
| A handoff in `.daily-dev/handoff/` (never in the artifact root) newer than the last commit, and the user is starting a session | `$dd-resume-handoff` |
| Uncommitted implementation changes outside `<artifacts>/` | `$dd-finalize`, which also moves work off the default branch |
| A plan in `<artifacts>/plans/` with `status: draft` | `$dd-refine-plan` |
| A plan with `status: ready` | `$dd-implement-plan` |
| A spec in `<artifacts>/specs/` with no shells yet | `$dd-draft-shells` |
| A shell in `<artifacts>/shells/` with no matching plan in `<artifacts>/plans/` | `$dd-pick-next-shell` |
| A branch with commits and no open PR | `$dd-create-pr`, which pushes the branch first |
| An open PR with unresolved review threads, or comments since its last push | `$dd-resolve-pr-comments` |
| An open PR with checks pending or failing, or waiting for review | `$dd-watch-pr` |
| A clean default branch and a new task | `$dd-planning` |
| A clean default branch and no task in mind | `$dd-pick-next-issue`, or `$dd-implement-improvements` when `<artifacts>/improvements.md` has entries |

Plans with `status: done` are finished; skip them.

## Skills That Sound Alike

| When the user wants | Use | Not |
|---|---|---|
| To try a UI change by hand before going on | `$dd-preview` | `$dd-smoke-test`, which the agent runs itself |
| A quick check that the app still works | `$dd-smoke-test` | `$dd-exploratory-test`, a much deeper multi-level session |
| To commit and push changes they already staged | `$dd-commit-staged-push` | `$dd-stage-commit-push`, which also picks the files to stage |
| Commit, push, and a PR in one go for changes they already staged | `$dd-ship` | `$dd-stage-commit-push`, which stages for you but opens no PR |
| Team rules for how each stage is done (plan, implement, test, review, ship) that every teammate's agent follows, or which of them apply to a change | `$dd-playbook` | `$dd-draft-standards`, which writes the coding standards reviews check |
| To write down the rules their reviews already enforce | `$dd-draft-standards` | `$dd-create-project-skills`, which captures conventions inferred from the code as skills |
| To keep lessons from this session | `$dd-self-improve` | `$dd-note-improvement`, which parks one out-of-scope idea |
| To find friction that repeats across many sessions | `$dd-retro` | `$dd-self-improve`, which reads only the current session |
| A review of their changes | `$dd-review-code` | `$dd-peer-review`, a single second opinion from another model |
| A full review of an open PR | `$dd-review-pr` | `$dd-review-code`, which reviews a diff without PR comments |
| To see PR comments without acting | `$dd-fetch-pr-comments` | `$dd-resolve-pr-comments`, which fixes and replies |
| Someone to keep a PR moving until ready | `$dd-watch-pr` | `$dd-resolve-pr-comments`, a single round |
| To know whether something is outdated or vulnerable | `$dd-review-dependencies` | `$dd-update-dependencies`, which upgrades |
| To decide whether to adopt X, or whether a CVE reaches them | `$dd-assess-adoption` | `$dd-review-dependencies`, which lists vulnerable packages without judging whether they reach the project |
| To improve a number a command measures (time, size, memory, pass rate) | `$dd-optimize` | `$dd-investigate`, which diagnoses why something is slow without trying changes |
| To find out why something fails | `$dd-investigate` | `$dd-explain-this`, which explains without diagnosing |
| To try competing options for how something should look or work before building it | `$dd-prototype` | `$dd-preview`, which runs an already-built change, or `$dd-idea-refinement`, which decides what to build |
| To learn a change deeply | `$dd-understand-change` | `$dd-explain-this`, a one-off explanation |
| Ideas for what to build or improve next in an area | `$dd-ideate` | `$dd-suggest-features`, which ranks ideas from SWOT, audit, or issue findings |
| To settle a hard design fork with competing proposals | `$dd-bakeoff` | `$dd-idea-refinement`, which explores one idea with you |
| To write down the product strategy | `$dd-draft-strategy` | `$dd-draft-standards`, which writes review rules |
| To catch up on what happened recently | `$dd-recap` | `$dd-understand-change`, which studies one change deeply |
| To work in an isolated worktree | `$dd-worktree` | a new branch in the current checkout, when isolation is not needed |
| To check that instructions, memory, and project skills still match the code | `$dd-refresh-knowledge` | `$dd-self-improve`, which adds lessons from this session |
| To plan but unsure how much | `$dd-planning` | `$dd-draft-plan` or `$dd-draft-spec` directly |
| To wrap up finished work | `$dd-finalize` | `$dd-ship`, which skips the polish, review, and changelog that `$dd-finalize` runs first |

## Troubleshooting

| Symptom | Fix |
|---|---|
| A skill keeps asking a question you always answer the same way, uses a model or command you don't want, or ignores a setting | Run `$dd-config`: it shows each setting with the layer that set it and any warning, and changes one |
| A skill is missing, or install, config, or hook problems | Run `$dd-check-daily-dev`, which also finds skills excluded in the install's record |
| The `daily-dev` command is not found although it was installed | Its folder is not on the `PATH`: run `uv tool update-shell` and open a new terminal, or call it as `"$(uv tool dir --bin)/daily-dev"` |
| A skill behaves like an older version | Run `$dd-update-daily-dev`; start a new session if the change does not show |
| Skills never track their steps | Set `tools.update_plan.enabled = true` in `~/.codex/config.toml`, or in the repository's `.codex/config.toml` for a Repository install, which also needs the project trusted (Daily-Dev's setup does both), and start a new session |
| Skills never ask structured questions outside Plan mode | Enable the `default_mode_request_user_input` feature (Step 4 of `~/.daily-dev/repo/codex/SETUP.md`) |
| The agent loses its place after a compaction | Turn on the compaction reminder hook (Step 8 of `~/.daily-dev/repo/codex/SETUP.md`), then trust it in `/hooks`, since Codex skips a new hook until it is trusted; until then, say "continue" |

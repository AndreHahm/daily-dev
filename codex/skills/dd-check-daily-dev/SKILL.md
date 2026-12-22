---
name: dd-check-daily-dev
description: "Check the health of the Daily-Dev installation for Codex: prerequisites, the local repo, config and pending migrations, installed skills, Codex settings, and the optional hooks. Reports every problem, then offers to fix the fixable ones. Use when the user asks to \"check daily-dev\", \"daily-dev doctor\", \"is daily-dev set up correctly\", \"why is a daily-dev skill missing\", \"verify my daily-dev install\", or \"diagnose daily-dev\"."
---

# Check Daily-Dev

Check the Daily-Dev installation for Codex and report what is missing, outdated, or misconfigured. Checking changes nothing; fixes run only after the user agrees. The `daily-dev` command-line tool runs the checks and fixes when it is installed. Without it, the local repo's [`SETUP.md`](../../SETUP.md) (at `~/.daily-dev/repo/codex/SETUP.md`) is the reference for what a complete installation looks like, and each fix follows the matching setup step.

## Task Tracking

At the start, use `update_plan` to track each step:

1. Run the checks
2. Report
3. Fix the chosen problems

## Step 1: Run the Checks

Look for the tool first: `command -v daily-dev`, then `"$(uv tool dir --bin)/daily-dev"` when that file is executable. Below, `daily-dev` means the one found. When neither finds it, run the checks under "Without the CLI", and in Step 3 follow that path too.

### With the CLI

Run `daily-dev doctor --json`. It changes nothing and exits 1 when it finds a problem. `installs` lists each install it checked, with its scope and root. Each entry of `findings` has an `id`, a `severity` (`problem` or `note`), a `message`, the `install` it concerns, and a `fix`: `auto` (repair puts it back without asking), `consent` (repair asks first), `user` (it needs the user), `update` (`daily-dev update` does it), or `none`. When it exits 2 or 3, or prints no JSON, quote what it printed, run the checks below instead, and in Step 3 follow that path too.

### Without the CLI

Run each check read-only and record the result as **ok**, **problem** (with the evidence and the setup step that fixes it), **off (optional)** for an optional setting the user has not enabled, or **skipped** (with the reason).

First find the install to check, following setup's "Install Scope" and "Install Target" sections. A Repository install of the current repository is the file in `~/.daily-dev/projects/` whose `codex.root` is the repository's top level (`git rev-parse --show-toplevel`) or, in a linked worktree, its main checkout (the parent of `git rev-parse --path-format=absolute --git-common-dir`, or, in a bare repository (first `git worktree list --porcelain` entry marked `bare`), the current worktree's own top-level, since a bare repository has no checkout at that parent). The User install exists when `~/.daily-dev/config.json` has `codex.ref`. A `codex` object that names its commit only as `codex.lastUpdateHead`, the key an older Daily-Dev wrote, is an install too: report it as a problem whose fix is `$dd-update-daily-dev`, which migrates the record, and skip the checks that read its commit. Check the Repository install when there is one, otherwise the User install, and name the scope in the report. Below, `$cfg`, `$skills`, `$toml`, `$h`, `$hooks`, `$hookcmd`, and `$instr` stand for that install's files from the Install Target table. When both installs exist, check 4 also reports it as a problem: Codex finds two skills of each name, treats a plain `$name` mention as ambiguous, and loads neither. When neither exists, report that Daily-Dev is not installed for this repository and skip checks 3 to 6. Run setup's Install Target block for the install being checked before reading its files, so that the variables are set; a command written inline below starts with `. ~/.daily-dev/target-codex.sh;`.

**The install's source.** Checks 3, 4, 5, and 8 compare with the files the install came from, never with the clone's checkout, which can be ahead of the install's release and would show false drift. For a link-mode install (`codex.linkSkills` is `true`) that source is the clone, `~/.daily-dev/repo`, which its links follow. Otherwise it is the commit `codex.ref` names, read without writing anything Daily-Dev keeps: a single file with `git -C ~/.daily-dev/repo show <ref>:<path>`, and the skills into a new scratch folder with `t=$(mktemp -d "${TMPDIR:-/tmp}/daily-dev-check.XXXXXX") && git -C ~/.daily-dev/repo archive <ref> codex/skills | tar -x -C "$t"`, which you remove afterwards. When `~/.daily-dev/trees/<ref>/` exists, it holds the same files and can be read instead; these checks never extract into it. When the clone does not have the commit, compare with the clone and say that the result may include upstream changes newer than the install. Below, `<src>/<path>` names a file or folder of that source.

1. **Prerequisites:** `git`, `jq`, and `gh` are on the `PATH`, and `gh auth status` succeeds. `claude` is on the `PATH` (recommended: peer review uses it), unless `.daily-dev/bin/dd-config get peerReview.mode` from the repository root reports `peerReview.mode` (default `auto`) as `off`; then it is not needed. Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` first; when the restore fails, as it does outside a git repository, take the default.
2. **Local repo:** `~/.daily-dev/repo` is a git repository with the remote that `repoMode` in `~/.daily-dev/config.json` implies. Note whether `codex.ref` in `$cfg` is behind the latest release, the newest `vX.Y.Z` tag on the remote's default branch: an update moves an install only to a release, never to the repo's `HEAD`.
3. **Config:** `~/.daily-dev/config.json` and `$cfg` parse with `jq`, and `codex.configVersion` in `$cfg` equals the highest version in `<src>/codex/MIGRATION.md`. A lower version means migrations are pending.
4. **Skills:** every skill folder in `<src>/codex/skills/`, minus `codex.excludeSkills`, exists in `$skills`. Count installed copies that differ from that source (`diff -rq`), which are customized. List leftover folders whose names match a Daily-Dev skill without the `dd-` prefix, from before the skills were renamed.
5. **Codex settings in `$toml`:** `tools.update_plan.enabled` is `true` (required: workflow skills track their steps with it). The optional settings from the setup guide, `default_mode_request_user_input` under `[features]` and `agents.max_threads`, are reported as on or off. Every `## <title>` section of `<src>/codex/ADDITIONS.md` appears in `$instr` (for the User install, `~/.codex/AGENTS.md` or the project's `AGENTS.md`) as a `# <title>` section: install writes each one a level up, as a top-level heading with the same title. In Repository scope, the project is trusted: `~/.codex/config.toml` has `trust_level = "trusted"` under `[projects."<root>"]` (or under the main checkout's path, for a linked worktree); without it Codex ignores `$toml` and `$h`, so the plan tool and the hooks are off, which is a problem. The files Install Target keeps out of git are ignored there (`git check-ignore`), unless `codex.skillsTracked` is `true`.
6. **Optional hooks:** for each of `codex.secretProtection`, `codex.taskContinuation`, and `codex.pythonShims` whose `enabled` is `true`, its scripts exist (for `codex.pythonShims`, also `dd-python-policy.sh`) and are executable in `$hooks`, they are registered in `$h` under `$hookcmd`, and `hooks.state` in `~/.codex/config.toml` has a trusted entry for each; an untrusted hook does not run. A feature the config does not mention has not been offered yet.
7. **Gitignore:** the repository's `.daily-dev/.gitignore` holds every line of `<src>/config/daily-dev.gitignore`, which lists the paths in `.daily-dev/` that must stay out of git: the resolver copy, personal files, and transient folders. A line counts when the file names the same path, with or without the leading or trailing `/`. The rest of `.daily-dev/` is meant to be shared, so its durable files showing up in git is expected, not a problem. Check the template's paths with `git check-ignore --no-index`; a path that is not ignored, or one git tracks (`git ls-files .daily-dev`), is a problem, since handoffs and the retro ledger can hold personal data or secrets. A repository without `.daily-dev/` has nothing to check yet. In every scope, a `.daily-dev/` line in the global gitignore (the file that `git config --global core.excludesfile` names, or Git's default `~/.config/git/ignore`) is a problem: an older setup added it, and it hides the durable files in every repository. So is a `/.daily-dev/` line in the repository's `.gitignore` or exclude file, which an older Repository install added: git then never reads `.daily-dev/.gitignore`. Removing either shows the durable files to git, so each is removed only after the user agrees.
8. **Daily-Dev settings:** the user copy `~/.daily-dev/bin/` holds `dd-config`, `config.schema.json`, `daily-dev.gitignore`, and `SHA256SUMS`, and they match `<src>/config/` (`cmp`). Run `~/.daily-dev/bin/dd-config bin status` from the current repository: it checks both copies against their `SHA256SUMS`, compares the current worktree's project copy in `.daily-dev/bin/` with the user copy, and lists the project files git tracks or does not ignore. Each entry under `problems` is a problem; entries under `notes`, such as a project copy that does not exist yet, are notes. A tracked project copy is a problem, because skills run it and anyone who can push could change it. A missing project copy is a problem only in a repository whose skills read settings. `.daily-dev/bin/dd-config validate`, run from the repository root so that its team and local layers are read too, reports no problems.

## Step 2: Report

Output a table of the checks with their results, then list each problem with its evidence and fix. With the CLI, the table lists the findings grouped by install, problems before notes, each with who fixes it. Lead with problems that break skills: missing skills, a disabled plan tool, missing prerequisites, and pending migrations. If every check passes (with the CLI: no finding has a `fix` other than `none`, since some fixable findings are notes), say so, call `update_plan` with a shortened step list that omits the remaining step, and skip to the continuation line at the end of Step 3.

## Step 3: Fix the Chosen Problems

### With the CLI

`daily-dev repair` fixes every `auto` and `consent` finding in one run; it never overwrites a skill the user changed. When no finding has one of those fixes, skip to the paragraph after next. Otherwise use `request_user_input` to offer **Repair** (Recommended) and **Leave it**, naming what repair would change. On **Repair**, run `daily-dev repair --json`. When it exits 4, nothing is written yet: its `questions` are the `consent` fixes, each a question only the user may answer. Ask each with `request_user_input`, labeling the option the question marks `recommended` as "(Recommended)". Write the answers as one JSON object of question `id` to option `value` to a file made with `mktemp "${TMPDIR:-/tmp}/daily-dev-answers.XXXXXX"`, run `daily-dev repair --json --answers <file> --confirm-user-answers`, and remove the file afterwards. Pass `--confirm-user-answers` only when the user picked every answer in the file; never answer a question yourself. When that run exits 4 again, ask only the newly listed questions, add them to the same file, and run it again.

Exit 0 or 1 means repair ran: it runs doctor again at the end, so report `fixed` and the findings left (exit 1 means some are left). On exit 2 or 3, for example when another run holds the lock, quote its `problems` and do not retry.

For an `update` finding, run the `$dd-update-daily-dev` skill when the user agrees. List each `user` finding with what the user does, such as installing a prerequisite, `gh auth login`, or trusting a hook in `/hooks`. Then skip to the continuation line at the end of this step.

### Without the CLI

Use `request_user_input` to ask which problems to fix, listing the fixable ones; problems that need the user, such as installing a prerequisite, signing in to `gh`, or trusting a hook in `/hooks`, are listed in the report with what to do instead. If `~/.daily-dev/repo` does not exist, Daily-Dev is not installed through its setup guide, so there is nothing to repair step by step: tell the user to run the setup from the Daily-Dev repository's root README (which clones the repo to `~/.daily-dev/repo`), and offer only the fixes that do not depend on the repo. Otherwise fix each chosen problem by following the matching step in `~/.daily-dev/repo/codex/SETUP.md`:

- Missing skills: copy each one from the repo, as in the setup step that installs skills.
- Pending migrations or an outdated install: run the `$dd-update-daily-dev` skill, which runs the migrations and updates the skills together.
- Codex settings, additions, and hooks: the corresponding setup step.
- Missing lines in `.daily-dev/.gitignore` (check 7): the block in setup Step 2, which adds only the lines the file lacks. An old `.daily-dev/` line in the global gitignore, or in the repository's `.gitignore` or exclude file: after the user agrees, with a warning that the durable files in `.daily-dev/` of their repositories then show up in git, remove exactly that line and leave every other line of the file.
- Daily-Dev settings (check 8): a missing or outdated resolver, by the "Install the Settings Resolver" block in setup Step 1. Invalid settings, by the `$dd-config` skill, which sets or unsets them. A tracked file, by `git rm --cached` on it after the user agrees. A missing or differing project copy, or one that fails its checksums, by `$dd-config sync`, which restores it from the user copy. A tracked or unignored handoff or retro ledger (check 7), by `git rm --cached` and its line in `.daily-dev/.gitignore`, after the user agrees.
- Leftover unprefixed folders: remove them, to the system trash where one is available, after confirming each one is an old copy of a Daily-Dev skill and not a skill of the user's own.

After the fixes, re-run the checks for the problems that were fixed and report the result.

Then update or check the active plan and proceed to any remaining task.

## Rules

- Steps 1 and 2 change nothing, apart from writing the install target file in `~/.daily-dev/` that setup's Install Target block writes on the path without the CLI, and the scratch folder of the install's source, which they remove.
- Fix only what the user agreed to, and never overwrite a customized skill without asking.

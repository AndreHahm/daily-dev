---
name: dd-resolve-findings
description: "Choose an implementation path (direct or plan) for evaluated findings and dispatch it. Direct path applies fixes directly; plan path runs $dd-planning. Use after $dd-evaluate-findings has tagged findings and they need to be implemented, or when the user asks to \"resolve findings\", \"apply evaluated findings\", or \"dispatch findings to implementation\"."
---

# Resolve Findings

Choose a path for evaluated findings and run it. Direct path applies fixes directly; plan path runs `$dd-planning`.

## Task Tracking

At the start, use `update_plan` to track each step:

1. Choose path
2. Run the chosen path

## Step 1: Choose Path

Read the settings first: run `.daily-dev/bin/dd-config get resolveFindings.path resolveFindings.autoFinalize` from the repository root, using `resolveFindings.path` (default `ask`) and `resolveFindings.autoFinalize` (default `true`). Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. When `resolveFindings.path` is `direct` or `plan`, take that path without asking and say in one line that settings chose it. The direct path uses `resolveFindings.autoFinalize`.

Present a summary of accepted findings (Apply verdict): count by complexity (mechanical fixes vs. architectural or design changes). Then, unless settings chose the path, use `request_user_input` to let the user choose:

- **Plan** — Run `$dd-planning` with the findings as the task
- **Direct** — Load `$dd-code-style`, run `$dd-apply-findings`, then run `$dd-finalize` unless settings turn that off

Suggest Plan when findings include complex or architectural changes, or when they are further symptoms of a design that earlier fixes on this branch already patched, since another direct fix would keep the wrong approach; when settings chose Direct, or the request already narrowed the fix (for example, the user chose the smallest fix), that choice wins: take Direct and name the pattern in one line. Suggest Direct when all findings are mechanical fixes.

## Step 2: Run the Chosen Path

Read the reference file for the confirmed path and follow its phases:

- **Direct path** — [references/direct-path.md](references/direct-path.md)
- **Plan path** — [references/plan-path.md](references/plan-path.md)

State the chosen path before continuing with the reference file.

Then update or check the active plan and proceed to any remaining task.

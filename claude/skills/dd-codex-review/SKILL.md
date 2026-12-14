---
name: dd-codex-review
description: "Run AI-powered code review using the codex CLI. Use when the user asks to \"codex review\", \"run codex review\", or \"review a commit with codex\"."
---

# Codex Review

AI-powered code review via the codex CLI. Runs non-interactively.

## Uncommitted Changes

```bash
codex review --uncommitted < /dev/null
```

## Against a Base Branch

```bash
codex review --base main < /dev/null
codex review --base develop < /dev/null
```

## Specific Commit

```bash
codex review --commit <sha> < /dev/null
codex review --commit HEAD~1 < /dev/null
```

## Custom Prompt

Cannot be combined with `--uncommitted`, `--base`, or `--commit`.

```bash
codex review "Focus on security issues and error handling" < /dev/null
```

## Options

- Use `--title` to add context when reviewing feature branches or PRs
- Run via the Bash tool (`timeout: 600000`, do not set `run_in_background`)
- Set `dangerouslyDisableSandbox: true` on every `codex` Bash call: codex needs network access to the OpenAI API and crashes inside the sandbox before the model runs
- Append `< /dev/null` unless you pass the prompt as `-` on stdin, so a non-TTY stdin can never hold the call open

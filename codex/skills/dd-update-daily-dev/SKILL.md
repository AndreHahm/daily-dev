---
name: dd-update-daily-dev
description: "Update installed Daily-Dev Codex skills from the local repo with a dynamic changelog, conflict resolution for customized skills, and guided user experience. Use when the user asks to \"update daily-dev\", \"update daily-dev skills\", \"reinstall daily-dev\", \"upgrade daily-dev\", or \"update daily-dev for codex\"."
---

# Update Daily-Dev

Read the latest update instructions from the local repo and follow them.

## Step 1: Read Instructions

Read `~/.daily-dev/config.json` to determine `repoMode`. Determine the upstream remote:

- Clone or source: `origin`
- Fork: `upstream`

Fetch the remote, then read the latest Codex UPDATE.md:

```bash
git -C ~/.daily-dev/repo fetch <remote>
git -C ~/.daily-dev/repo show <remote>/main:codex/UPDATE.md
```

## Step 2: Follow Instructions

Follow the fetched UPDATE.md instructions from start to finish. The fetch from Step 1 satisfies Phase 1 Step 1's fetch requirement.

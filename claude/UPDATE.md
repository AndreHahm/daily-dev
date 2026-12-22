# Update Daily-Dev

Update every Daily-Dev install of the Claude Code edition from the local repo at `~/.daily-dev/repo/`. The `daily-dev` command-line tool ([`cli/README.md`](../cli/README.md)) is the automated path; the manual update below is for installs without it.

## Update with the daily-dev CLI

When `daily-dev` is installed (`command -v daily-dev`, or `"$(uv tool dir --bin)/daily-dev"` when uv's tool folder is not on `PATH`), run `daily-dev update` (or that path) and skip the manual update. It updates every install, the User installs first, to one pinned release of the Daily-Dev remote (`upstream` for a fork, `origin` otherwise): the latest `vX.Y.Z` tag on that remote's default branch within the major version of the oldest install, never a tag off that branch. It asks before it crosses to a newer major, shows that major's changelog, and `--yes` stays. An install already past that release keeps its files and `ref`, and only its record migrations run. When no install has a release at or before its `ref` (a record from before the releases, or a `ref` the clone cannot resolve), it takes the latest release of any major without asking. With no release at all the update refuses, unless every install is in link mode. The CLI itself and the resolver never move back to an older commit. `--to <ref>` (a commit id, a `vX.Y.Z` tag, or a branch name) pins that commit instead, and asks first when it is not on the default branch, and when it comes before an install's `ref` (`downgrade`, naming those installs; `--yes` stops without writing). A rollback moves only the installs; the CLI itself and the resolver stay as they are. Everything an install gets comes from the source tree of the pinned commit, never from the clone's checkout, which the update leaves alone; only a link-mode install follows the clone: the update fast-forwards the clone's branch to the default branch's head and records the clone's HEAD as the install's `ref`. A clone on another branch, or one that diverged, is reported while planning, and the link-mode installs wait while the others update. It updates migrations, skills, settings, ignore rules, instruction additions, hooks, permission presets, and MCP servers. It plans before it writes and asks every question at once. For a skill the user customized it asks whether to merge, overwrite, skip, or exclude it, and asks the same for a renamed or removed skill the user changed, and for a new upstream skill whose name collides with one of the user's; `--yes` takes the answer that keeps the user's work. It reinstalls the CLI itself only when the user agrees or `--allow-self-update` is given.

A merge is prepared, never applied. `~/.daily-dev/merges/<run>/` holds each skill's `base` (old upstream), `ours` (installed copy), and `theirs` (new upstream), and a `result` folder with a `git merge-file` proposal for each file both sides changed. Review `result` against the other three, resolve every conflict (a conflict git marks no lines for, such as a binary file, needs `"resolved": true` in its entry in `manifest.json`), then run `daily-dev update --finish-merges`, which installs it. Until then, that install keeps its `ref`, the commit it is at.

A run that stops for answers leaves `~/.daily-dev/update-state.json`, so the next run updates to the same commit; `--restart` plans again from a fresh fetch. An interrupted run resumes at the step that failed. Without a terminal, a run with unanswered questions exits 4 and lists them with the plan they decide. Run it as `daily-dev update --json` and answer them as the [Automated](SETUP.md#automated) section of SETUP.md says for `daily-dev install`: ask the user, keep every answer in one answers file, rerun with `--answers <file>` until the exit code is not 4, and pass `--confirm-user-answers` only for answers the user gave to user-only questions, such as `selfUpdate`, `crossMajor`, `offBranch`, and `downgrade`.

## Manual Update

Without the CLI, update in three phases for each install target. Phase 1 fetches the remote, runs the migrations, and builds a changelog for the user to approve. Phase 2 sorts every skill into a category of the audit matrix, so that no installed copy the user changed is overwritten or removed without asking. Phase 3 extracts the release's files, applies the matrix, merges customized skills, and refreshes the instruction additions, hooks, rules, resolver, and MCP servers. Migrations above Version 10 need the CLI, so this path runs the migrations up to Version 10 only.

## Phase 1: Analysis

Phase 1 finds the install targets, runs the migrations that bring each one to the current version, and shows the user what the update changes before any skill is touched.

### Step 1: Fetch the Latest Release

Read `~/.daily-dev/config.json` for `repoMode` (top-level: `"clone"`, `"fork"`, or `"source"`). The update reads the releases of the Daily-Dev remote: `upstream` for a fork, `origin` for a clone or a source checkout.

An update moves each install to the latest release: a `vX.Y.Z` tag whose commit is on that remote's default branch. It never moves an install to the branch's newest commit, to a tag off that branch, or back to a release older than the install's `ref`. The block fetches the default branch and the `v*` tags, keeping the tags in `refs/daily-dev/tags/`, the namespace the CLI reads, so the clone's own tags and other remotes' tags never count. It prints the branch, then each release, oldest first, with its commit. For a fork, set `r=upstream` on the first line:

```bash
r=origin   # a fork: r=upstream
repo=~/.daily-dev/repo
b=$(git -C "$repo" ls-remote --symref -- "$r" HEAD | awk '$1 == "ref:" && $3 == "HEAD" { sub("^refs/heads/", "", $2); print $2; exit }')
case "$b" in ""|-*|*[*:+[:space:]]*|*@\{*) echo "cannot tell the default branch of $r (got '$b')" >&2; exit 1 ;; esac
git -C "$repo" check-ref-format "refs/heads/$b" || { echo "$r names '$b' as its default branch, which is no plain branch name" >&2; exit 1; }
git -C "$repo" fetch --quiet --no-tags -- "$r" "+refs/heads/$b:refs/remotes/$r/$b" || exit 1
git -C "$repo" fetch --quiet --prune --no-tags -- "$r" '+refs/tags/v*:refs/daily-dev/tags/v*' || exit 1
git -C "$repo" symbolic-ref "refs/remotes/$r/HEAD" "refs/remotes/$r/$b"
rels=$(git -C "$repo" for-each-ref --format='%(refname:strip=3)' refs/daily-dev/tags |
  grep -E '^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$' |
  while read -r t; do git -C "$repo" merge-base --is-ancestor "refs/daily-dev/tags/$t^{commit}" "refs/remotes/$r/$b" && echo "$t"; done |
  sort -t. -k1.2,1n -k2,2n -k3,3n)
[ -n "$rels" ] || { echo "$r/$b has no release yet (a vX.Y.Z tag on it)" >&2; exit 1; }
echo "branch: $r/$b"
printf '%s\n' "$rels" | while read -r t; do echo "$t $(git -C "$repo" rev-parse "refs/daily-dev/tags/$t^{commit}")"; done
```

When the remote has no release yet, stop: the manual path updates copied skills only to a release. A link-mode install follows the clone instead (Phase 2), so it needs no release.

Choose the one release every install updates to, as `daily-dev update` does, reading each install's `claude.ref` from its record (see Install Targets below):

1. An install's major version is that of its own release, the listed release whose commit is its `ref`, or else that of the nearest listed release before its `ref`, the newest one for which `git -C ~/.daily-dev/repo merge-base --is-ancestor <commit> <ref>` exits 0. An install whose `ref` the clone does not have, or that no release comes before, such as a record from before the releases, has none. A link-mode install does not count.
2. When no install has a major version, take the last release listed, whatever its major.
3. Otherwise take the latest release of the oldest install's major. When a release of a higher major exists, take only the next major, the lowest one above it, and its latest release: show that major's `##` sections of `git -C ~/.daily-dev/repo show <its commit>:CHANGELOG.md`, then use `AskUserQuestion` to ask whether to cross to it, recommending to stay. Never offer a major beyond that one.

Below, `<tag>` is the chosen release, `<pin>` its commit, and `<remote>/<branch>` the branch.

### Install Targets

Daily-Dev is installed either for the user or for single repositories; see [SETUP.md](SETUP.md) Step 1, "Install Scope". The User install exists when `~/.daily-dev/config.json` has `claude.ref`, the commit the install is at. A record that an older Daily-Dev wrote names that commit `claude.lastUpdateHead` instead: read it as `claude.ref` below, and Step 7 renames it. Each file in `~/.daily-dev/projects/` with a `claude` object is a Repository install of `claude.root`. If that root no longer exists, ask whether to drop the record, and skip it.

Run Phase 1 Step 2 to Phase 3 Step 7 once for each install target, starting with the User install. For each one, first run the Install Target block from SETUP.md Step 1 with that target's scope and root, which writes `~/.daily-dev/target-claude.sh`; every command below loads that file, and the prose names its variables (`skills`, `s`, `sl`, `cfg`, `hooks`, `instr`). Commands written inline in prose and tables also use those variables, so start each one with `. ~/.daily-dev/target-claude.sh;`. Skip a migration that does not apply to the target's scope; MIGRATION.md's preface sets the default. After the last target, remove `~/.daily-dev/target-claude.sh`.

### Step 2: Run Migrations

**Current version: 14**

Migrations change an install's files and config when Daily-Dev changes how it installs. With the CLI, `daily-dev update` runs them all (see [Update with the daily-dev CLI](#update-with-the-daily-dev-cli)); on this manual path, run the migrations up to Version 10 only, since the later ones need the CLI.

Read `configVersion` from `$cfg`, looking at `claude.configVersion` first and falling back to top-level `configVersion` for legacy installs (default: `0` if missing). Migrations run before any head comparison so legacy users on a current commit still pick up schema migrations.

If `configVersion` equals the current version, skip to Step 3.

Otherwise, read `MIGRATION.md` from the fetched remote:

```bash
git -C ~/.daily-dev/repo show <pin>:claude/MIGRATION.md
```

For each migration where the version number is greater than `configVersion`, in ascending order:

1. Check the migration's **Condition**. If the condition is not met and a **Skip if** clause applies, skip it.
2. Otherwise, follow the migration's **Steps**.
3. After completing (or skipping) the migration, continue to the next one.

After all migrations are processed, set `claude.configVersion` in `$cfg` to the highest version processed, which is at most 10 on this path. Never lower it: an install the CLI updated may already be at a higher version.

If any migration initialized config and reported completion (e.g., a first-time migration that sets up the repo), stop here. The user can run `/dd-update-daily-dev` again to continue with the normal update flow.

### Step 3: Compare State

Read from `$cfg`:

- `claude.excludeSkills` (default: `[]`)
- `claude.ref` — the commit the install is at

Compare `claude.ref` with `<pin>`:

- **The same commit:** the install is up to date. Report it and move on to the next install target, or stop after the last one.
- **`<pin>` comes before it** (`git -C ~/.daily-dev/repo merge-base --is-ancestor <pin> <ref>` exits 0): the install is ahead of the latest release, for example after a source-mode submit, and an update never moves it back. Report that it stays where it is until a newer release exists, and move on.
- **Otherwise** the install updates to `<pin>`. A `ref` the clone does not have counts as behind; Phase 2 then treats every installed skill as a collision.

A link-mode install (`claude.linkSkills` is `true`) follows the clone, not the releases: compare `claude.ref` with `<remote>/<branch>` instead, and update it when they differ.

### Step 4: Build Changelog

The changelog is for user-facing display only. Destructive behavior in Phase 3 is driven by Phase 2's audit matrix, not by these categories.

Use local git commands to detect changes since `claude.ref`. Use the upstream remote determined in Step 1. The angle-bracket `<ref>` in the snippets below is the shell placeholder for that value.

```bash
# Changed skill files
git -C ~/.daily-dev/repo diff --name-status <ref>..<pin> -- claude/skills/

# Commit history for context
git -C ~/.daily-dev/repo log --oneline <ref>..<pin> -- claude/skills/
```

From the `--name-status` output, each entry has a status (`A` added, `D` deleted, `M` modified, `R` renamed with old path). Group by skill name (extract from `claude/skills/<name>/...`).

For each modified or renamed skill, read both versions of the SKILL.md:

```bash
# Old version
git -C ~/.daily-dev/repo show <ref>:claude/skills/<name>/SKILL.md

# New version
git -C ~/.daily-dev/repo show <pin>:claude/skills/<name>/SKILL.md
```

Read both versions and write a concise, plain-language summary of what changed. Focus on what the change means for the user: new capabilities, changed behavior, renamed commands, removed features. Flag anything that could be a breaking change (renamed skills that other skills reference, removed steps, changed interfaces).

For added skills, read their new SKILL.md and summarize what they do.

Also check for changes to `claude/ADDITIONS.md`:

```bash
git -C ~/.daily-dev/repo diff --name-status <ref>..<pin> -- claude/ADDITIONS.md
```

If modified, read both versions and summarize what changed: new sections added, existing sections updated, or sections removed.

### Step 5: Present Changelog

Output the changelog as text. Example format:

```
Daily-Dev Update Available

Added:
- /new-skill — Brief description of what it does

Removed:
- /old-skill

Renamed:
- /old-name → /new-name

Modified:
- /skill-a — Now launches 4 review agents instead of 3, adds clarity review
- /skill-b — Delegates to /dd-review-code instead of running review inline

⚠ Breaking: /old-name renamed to /new-name — update any custom workflows

CLAUDE.md Additions:
- Updated "Skill Loading" — added new rule about X
- New section "Section Name" — brief description
```

Then use `AskUserQuestion` to ask whether to proceed with the update. If the user declines, stop.

## Phase 2: Resolution

Phase 2 decides what happens to each skill before anything is written. It compares three trees, the old upstream at `claude.ref`, the new upstream, and the installed copies, so that the categories below rest on what actually differs rather than on the changelog. Categories that cannot lose a change the user made are handled without asking; the others are questions for the user.

**Link mode:** if `claude.linkSkills` is `true`, the installed skills are links into `~/.daily-dev/repo`, so the fast-forward in Phase 3 Step 1 updates them and there are no installed copies to compare or merge. Skip Phase 2 and Phase 3 Steps 2 and 3. Before the fast-forward, check `git -C ~/.daily-dev/repo status --short`: local edits are the maintainer's work in progress, so ask whether to commit or stash them first. After it, link every new skill folder (`ln -sfn ~/.daily-dev/repo/claude/skills/<name> "$skills/<name>"`, minus `claude.excludeSkills`). When that name is already taken in `$skills/` by a folder or by a link that points outside `~/.daily-dev/repo/claude/skills/`, leave it in place and report it instead of replacing it. Then remove the links in `$skills/` that point into `~/.daily-dev/repo/claude/skills/` (check with `readlink`) and whose target no longer exists or whose name is now in `claude.excludeSkills`. Never remove a real folder or a link that points elsewhere; both are the user's own. Then continue with Phase 3 Step 4.

### Step 1: Build the Audit Matrix

Detection runs over **every** skill in the union of installed, old upstream, and new upstream — independent of the changelog. Phase 3's destructive operations gate strictly on the matrix, so any deviation between an installed skill and its old upstream baseline surfaces here, not in Phase 3.

Materialize the old upstream skill tree once:

```bash
rm -rf "$HOME/.daily-dev/update-tmp" && mkdir -p "$HOME/.daily-dev/update-tmp/new"
git -C ~/.daily-dev/repo archive <ref> -- claude/skills/ 2>/dev/null | tar -x -C "$HOME/.daily-dev/update-tmp"
git -C ~/.daily-dev/repo archive <pin> -- claude/skills/ | tar -x -C "$HOME/.daily-dev/update-tmp/new"
mkdir -p "$HOME/.daily-dev/update-tmp/claude/skills"
```

The new upstream tree at `$HOME/.daily-dev/update-tmp/new/claude/skills` serves the **Already current** check below.

Each shell command runs in a fresh shell, so the old upstream tree lives at the fixed path `$HOME/.daily-dev/update-tmp` rather than in a variable. Every later step refers to that path directly; Phase 3 Step 7 removes it.

The trailing `mkdir -p` handles the case where `<ref>` predates the `claude/skills/` path: the archive emits no entries and the directory wouldn't otherwise exist, which would cause the diff step below to error on a missing path. With an empty old-upstream tree, every installed skill routes into the **Collision** category (old absent, new present, installed present) and the user is asked once per skill whether to overwrite with the fresh upstream.

Enumerate the union of skill names from three sources, deduplicated:

```bash
. ~/.daily-dev/target-claude.sh || exit 1
# Old upstream
git -C ~/.daily-dev/repo ls-tree -d --name-only <ref> -- claude/skills/ | xargs -n1 basename
# New upstream
git -C ~/.daily-dev/repo ls-tree -d --name-only <pin> -- claude/skills/ | xargs -n1 basename
# Installed
ls -1 "$skills" 2>/dev/null
```

**User-managed links:** an installed entry that is a symlink (`test -L "$skills/<name>"`) is the user's own link, for example to a fork of the skill, because copy mode installs only folders. Categorize it as **User-managed link** before rename detection and skip all flags for it. Never diff, merge, overwrite, migrate, or remove it: `git diff --no-index` compares the link rather than its content, so the skill would show as customized, and Merge or Overwrite would replace the link with a copy. List it in the summary so the user knows it was left alone.

**Detect skill renames** before flag computation. A skill rename is signaled when `git diff --name-status -M` reports an `R` status on a `SKILL.md` between two skill directories:

```bash
git -C ~/.daily-dev/repo diff --name-status -M <ref>..<pin> -- claude/skills/ |
  awk -F'\t' '/^R/ && $2 ~ "^claude/skills/[^/]+/SKILL\\.md$" && $3 ~ "^claude/skills/[^/]+/SKILL\\.md$" {
    old=$2; new=$3
    sub("claude/skills/", "", old); sub("/SKILL.md", "", old)
    sub("claude/skills/", "", new); sub("/SKILL.md", "", new)
    print old "\t" new
  }'
```

Build a map of `(old → new)` pairs. For names appearing as either side of a rename, categorize as **Renamed** and skip the standard 4-flag matrix below for both old and new names. A **User-managed link** at either name takes precedence: leave that name alone, and treat the other name as if it were not part of a rename. A Renamed entry has two sub-cases:

| Sub-case | Detection | Default |
|---|---|---|
| **Renamed, clean** | `git diff --no-index --quiet -- "$HOME/.daily-dev/update-tmp/claude/skills/<old-name>" "$skills/<old-name>"` exits 0 | Auto-migrate in Phase 3 |
| **Renamed, customized** | same diff exits 1 | Ask user (Migrate / Skip / Exclude) |

If git's rename detection threshold isn't met (e.g., the rename also rewrote `SKILL.md` substantially), the rename falls through to the standard matrix as Removed-upstream + New-upstream — data is still safe (Removed-upstream prompts on customized installs); the UX just doesn't recognize the rename.

For each remaining `<name>` (i.e., names not paired in the rename map), compute four flags:

| Flag | How |
|---|---|
| `old_exists` | `git -C ~/.daily-dev/repo cat-file -e <ref>:claude/skills/<name>/SKILL.md 2>/dev/null` (exit 0 means exists) |
| `new_exists` | `git -C ~/.daily-dev/repo cat-file -e <pin>:claude/skills/<name>/SKILL.md 2>/dev/null` (exit 0 means exists) |
| `installed_exists` | `test -d "$skills/<name>"` |
| `clean` | only when `old_exists` and `installed_exists` are both true: `git diff --no-index --quiet -- "$HOME/.daily-dev/update-tmp/claude/skills/<name>" "$skills/<name>"` (exit 0 → clean, exit 1 → customized) |

Use `git diff --no-index` rather than POSIX `diff -rq`. Git diff understands file modes (regular vs executable), symlinks, and gitlinks; POSIX diff misses mode and symlink target changes.

Combine the flags into one of these categories:

| `old_exists` | `new_exists` | `installed_exists` | `clean` | Category |
|---|---|---|---|---|
| ✓ | ✓ | ✓ | ✓ | **Modified, clean** |
| ✓ | ✓ | ✓ | ✗ | **Modified, customized** |
| ✓ | ✗ | ✓ | ✓ | **Removed upstream, clean** |
| ✓ | ✗ | ✓ | ✗ | **Removed upstream, customized** |
| ✗ | ✓ | ✓ | — | **Collision** |
| ✗ | ✓ | ✗ | — | **New upstream** |
| ✗ | ✗ | ✓ | — | **User-local** |
| ✓ | ✓ | ✗ | — | **User-uninstalled** |
| ✓ | ✗ | ✗ | — | **Already gone** |

When `old_exists` and `new_exists` are both true and the upstream content is identical between `<ref>` and `<pin>` for that skill, mark the entry as **No-op** regardless of the `clean` flag — the skill didn't actually change upstream.

When `new_exists` and `installed_exists` are both true and the installed copy already equals the new upstream (`git diff --no-index --quiet -- "$HOME/.daily-dev/update-tmp/new/claude/skills/<name>" "$skills/<name>"` exits 0), mark the entry as **Already current**, before the other categories. This happens when a teammate committed the update to a repository whose install is tracked, and it needs no action.

### Step 2: Resolve

For each category that requires user input, use `AskUserQuestion`. Auto-handled categories (no prompt): **Already current**, **Modified, clean**, **Removed upstream, clean**, **Renamed, clean**, **New upstream**, **User-local**, **User-managed link**, **User-uninstalled**, **Already gone**, **No-op**.

**Modified, customized**

```
/<skill-name> has upstream changes, but you've customized your local copy.

What changed upstream:
- [summary from changelog]

Options:
1. Merge — apply upstream changes while preserving your customizations
2. Overwrite — replace with upstream version (customizations will be lost)
3. Skip — keep your version unchanged
4. Exclude — skip and exclude from future updates
```

**Removed upstream, customized**

```
/<skill-name> was removed upstream, but you've customized your local copy.

Options:
1. Remove — delete the customized installed copy
2. Keep — leave it installed; will surface again on the next update
3. Exclude — leave it installed and exclude from future updates
```

**Collision** (a locally installed skill shares a name with a NEW upstream skill)

```
/<skill-name> is locally installed but is also a NEW upstream skill of the same name. They are different things at the same path.

Options:
1. Overwrite — replace your local version with the upstream skill
2. Keep — keep your local version, skip installing the upstream one
3. Exclude — keep your local and exclude this name from future updates
```

**Renamed, customized**

```
/<old-name> was renamed upstream to /<new-name>, but you've customized your local copy.

What changed in the upstream rename:
- [summary from changelog]

Options:
1. Migrate — rename your installed copy to /<new-name>, then merge your customizations into the new upstream version
2. Skip — leave /<old-name> installed at the old name, don't install /<new-name>
3. Exclude — same as Skip, plus exclude both names from future updates
```

### Step 3: Save Customized Content

Before proceeding to Phase 3, snapshot the entire installed directory of every skill where the user chose **Merge** (Modified-customized) or **Migrate** (Renamed-customized). The saved tree must include any customized files under `scripts/`, `references/`, `assets/`, or net-new paths the user added.

```bash
. ~/.daily-dev/target-claude.sh || exit 1
# For Modified-customized + Merge:
saved="$HOME/.daily-dev/update-tmp/saved/<name>"
mkdir -p "$(dirname "$saved")"
cp -r "$skills/<name>/" "$saved"

# For Renamed-customized + Migrate (key the snapshot under the NEW name so Phase 3 Step 3 finds it next to the fresh install):
saved="$HOME/.daily-dev/update-tmp/saved/<new-name>"
mkdir -p "$(dirname "$saved")"
cp -r "$skills/<old-name>/" "$saved"
```

## Phase 3: Execution

Phase 3 carries out what Phase 2 decided, then refreshes everything else the install holds. The state is saved last, so an install whose update did not finish is compared against its old head next time.

### Step 1: Extract the Release

An install reads everything it gets from the release's files, never from the clone's checkout, which the update leaves where it is. Extract `<pin>` once into the source-tree cache the CLI shares, `~/.daily-dev/trees/<pin>/`; a folder that exists there is complete and is reused:

```bash
pin=<pin>; trees=~/.daily-dev/trees
[ -d "$trees/$pin" ] || { mkdir -p "$trees" && tmp=$(mktemp -d "$trees/.$pin.XXXXXX") && git -C ~/.daily-dev/repo archive "$pin" | tar -x -C "$tmp" && mv "$tmp" "$trees/$pin"; }
```

From here on, wherever this guide, or a SETUP.md block it runs, reads Daily-Dev's files under `~/.daily-dev/repo/claude/` or `~/.daily-dev/repo/config/`, read them under `~/.daily-dev/trees/<pin>/claude/` and `~/.daily-dev/trees/<pin>/config/` instead: replace that path in the block before running it.

**Link mode:** the links point into the clone, so a link-mode install moves the clone's branch instead. When `git -C ~/.daily-dev/repo symbolic-ref --short HEAD` names `<branch>`, run `git -C ~/.daily-dev/repo merge --ff-only <remote>/<branch>`. When it names another branch, or the merge cannot fast-forward because the clone diverged, report it and leave that install as it is. Link-mode installs read their files from the clone.

### Step 2: Apply Matrix Actions

Build the exclusion set from `claude.excludeSkills` plus any skill where the user chose Exclude in Phase 2.

For each skill in the audit matrix that is not excluded, execute the action determined by its category:

| Category | Action |
|---|---|
| Modified, clean | `rm -rf "$skills/<name>"` then `cp -r ~/.daily-dev/trees/<pin>/claude/skills/<name> "$skills/<name>"` |
| Modified, customized + Merge | `rm -rf "$skills/<name>"` then `cp -r ~/.daily-dev/trees/<pin>/claude/skills/<name> "$skills/<name>"` (Step 3 then re-applies the saved customizations) |
| Modified, customized + Overwrite | same as Modified, clean |
| Modified, customized + Skip | no action |
| Removed upstream, clean | `rm -rf "$skills/<name>"`, warn the user |
| Removed upstream, customized + Remove | `rm -rf "$skills/<name>"` |
| Removed upstream, customized + Keep | no action |
| Collision + Overwrite | `rm -rf "$skills/<name>"` then `cp -r ~/.daily-dev/trees/<pin>/claude/skills/<name> "$skills/<name>"` |
| Collision + Keep | no action |
| Renamed, clean | `rm -rf "$skills/<old-name>"` then `cp -r ~/.daily-dev/trees/<pin>/claude/skills/<new-name> "$skills/<new-name>"` |
| Renamed, customized + Migrate | `rm -rf "$skills/<old-name>"` then `cp -r ~/.daily-dev/trees/<pin>/claude/skills/<new-name> "$skills/<new-name>"` (Step 3 then re-applies the saved customizations to the new path) |
| Renamed, customized + Skip | no action |
| New upstream | `cp -r ~/.daily-dev/trees/<pin>/claude/skills/<name> "$skills/<name>"` |
| Already current, User-local, User-managed link, User-uninstalled, Already gone, No-op | no action |

### Step 3: Merge Customized Skills

For each skill where the user chose **Merge** (Modified-customized) or **Migrate** (Renamed-customized):

1. After Phase 3 Step 2's rm + cp, the install holds the fresh upstream version. Identify the three relevant trees per case:

   | User choice | Install path | Saved tree | Old upstream baseline |
   |---|---|---|---|
   | Merge (Modified) | `"$skills/<name>/"` | `$HOME/.daily-dev/update-tmp/saved/<name>/` | `$HOME/.daily-dev/update-tmp/claude/skills/<name>/` |
   | Migrate (Renamed) | `"$skills/<new-name>/"` | `$HOME/.daily-dev/update-tmp/saved/<new-name>/` | `$HOME/.daily-dev/update-tmp/claude/skills/<old-name>/` |

2. Walk the saved customized tree. For each file path relative to the skill root:
   - **Present in saved, absent in fresh upstream** — net-new user file. Copy back to the install verbatim.
   - **Present in saved, present in fresh upstream, byte-identical to old upstream baseline** — file is uncustomized at this path. Leave the fresh upstream version in place.
   - **Present in saved, present in fresh upstream, differs from old upstream baseline** — customized file. Make an Agent tool call (`model: "opus"`, not in the background) with three inputs (saved customized version, old upstream baseline at that path, fresh upstream version now installed). Instruct it to preserve the user's customizations while incorporating upstream changes. The agent writes the merged result back to the install path.
   - **Absent in saved, present in fresh upstream** — user deleted this file. Use `AskUserQuestion` to decide: restore from upstream or honor the deletion.

### Step 4: Sync CLAUDE.md Additions

If `claude/ADDITIONS.md` changed since `claude.ref` (detected in Phase 1 Step 4):

1. Read `claude/ADDITIONS.md` from `~/.daily-dev/trees/<pin>/`
2. Read `$instr`
3. For each `##` section in `claude/ADDITIONS.md`:
   - If no matching `#` section exists in the user's file → **new**
   - If a matching section exists but content differs → **changed**
   - If content matches → skip
4. If there are new or changed sections, use `AskUserQuestion`:

```
CLAUDE.md additions updated:

New:
- "Section Name" — brief description

Changed:
- "Section Name" — what changed

Apply to $instr?
```

5. If approved, update `$instr`:
   - Append new sections as `#` headers
   - Replace changed sections with the updated content

Never overwrite unrelated user instructions.

### Step 5: Refresh Hooks and Rules

First refresh the settings resolver with the commands from [SETUP.md](SETUP.md) Step 1, "Install the Settings Resolver". Always run them, since every skill reads its settings through the resolver. A project copy in a repository's `.daily-dev/bin/` keeps the old version until `~/.daily-dev/bin/dd-config bin sync`, run in that repository, refreshes it. Until then, a skill that asks it for a newer key gets exit 1 and says Daily-Dev needs updating, and `bin status` there reports that the copies differ.

Skip the rest of this step unless `claude.secretProtection.enabled`, `claude.taskContinuation.enabled`, or `claude.pythonShims.enabled` is `true`, or `claude.permissionPresets.presets` is non-empty, in `$cfg`. Every command below is safe to repeat: the copy overwrites the scripts, hooks that are already registered are skipped, and rules that are not managed are never touched.

1. If any hook feature is enabled, reinstall the hook scripts with the commands from [SETUP.md](SETUP.md) Step 6, item 1.
2. If `claude.secretProtection.enabled` is `true`, re-register its hooks with the commands from SETUP.md Step 6, item 2.
3. If `claude.taskContinuation.enabled` is `true`, re-register its hooks with the commands from SETUP.md Step 7, item 2. This also registers hooks the feature gained since the user enabled it.
4. If `claude.pythonShims.enabled` is `true`, reinstall the shims folder and re-register its hook with the commands from SETUP.md Step 11, items 1 and 2.
5. If `claude.secretProtection.enabled` is `true`, reconcile the deny rules with the presets listed in `claude.secretProtection.presets`. Rules the presets gained are added and recorded as managed; managed rules the presets dropped are removed. Rules that are not managed are never touched:

   ```bash
   . ~/.daily-dev/target-claude.sh || exit 1
   want=$(jq -cn --argjson names "$(jq -c '.claude.secretProtection.presets' "$cfg")" '[inputs | select(.name as $n | $names | index($n)) | (.deny // [])[]] | unique' ~/.daily-dev/repo/claude/presets/*.json)
   new=$(jq -c --argjson w "$want" '(.permissions.deny // []) as $have | [$w[] | select(. as $r | $have | index($r) | not)]' "$s")
   drop=$(jq -c --argjson w "$want" '[.claude.secretProtection.managedDeny[] | select(. as $r | $w | index($r) | not)]' "$cfg")
   jq --argjson n "$new" --argjson d "$drop" '.permissions.deny = ([(.permissions.deny // [])[] | select(. as $r | $d | index($r) | not)] + $n)' "$s" > "$s.dd-tmp" && mv "$s.dd-tmp" "$s"
   jq --argjson n "$new" --argjson d "$drop" '.claude.secretProtection.managedDeny = ([.claude.secretProtection.managedDeny[] | select(. as $r | $d | index($r) | not)] + $n | unique)' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
   echo "added: $(jq length <<<"$new"), removed: $(jq length <<<"$drop")"
   ```

6. If `claude.permissionPresets.presets` is non-empty, reconcile the allow, ask, and deny rules with those presets in the same way, tracked under `claude.permissionPresets.managed`:

   ```bash
   . ~/.daily-dev/target-claude.sh || exit 1
   for kind in allow ask deny; do
     want=$(jq -cn --argjson names "$(jq -c '.claude.permissionPresets.presets' "$cfg")" --arg k "$kind" '[inputs | select(.name as $n | $names | index($n)) | (.[$k] // [])[]] | unique' ~/.daily-dev/repo/claude/presets/*.json)
     new=$(jq -c --argjson w "$want" --arg k "$kind" '(.permissions[$k] // []) as $have | [$w[] | select(. as $r | $have | index($r) | not)]' "$s")
     drop=$(jq -c --argjson w "$want" --arg k "$kind" '[(.claude.permissionPresets.managed[$k] // [])[] | select(. as $r | $w | index($r) | not)]' "$cfg")
     jq --argjson n "$new" --argjson d "$drop" --arg k "$kind" '.permissions[$k] = ([(.permissions[$k] // [])[] | select(. as $r | $d | index($r) | not)] + $n)' "$s" > "$s.dd-tmp" && mv "$s.dd-tmp" "$s"
     jq --argjson n "$new" --argjson d "$drop" --arg k "$kind" '.claude.permissionPresets.managed[$k] = ([(.claude.permissionPresets.managed[$k] // [])[] | select(. as $r | $d | index($r) | not)] + $n | unique)' "$cfg" > "$cfg.dd-tmp" && mv "$cfg.dd-tmp" "$cfg"
     echo "$kind added: $(jq length <<<"$new"), removed: $(jq length <<<"$drop")"
   done
   ```

Include the added and removed rule counts in the final summary.

### Step 6: Refresh the Repository and MCP Servers

1. **Project copy:** in Repository scope, run `/dd-config init` from `<root>` with the Skill tool, which refreshes the project copy of the resolver from the user copy that Step 5 refreshed and rewrites `.daily-dev/config.example.json`, so that it lists keys the update added. If the session cannot load the skill, run this block instead. It does the same: it does nothing outside Repository scope, stops when git tracks a resolver in `.daily-dev`, restores the project copy with `bin sync`, writes the example with that copy only when its content changed, and names each path git should ignore but does not:

   ```bash
   . ~/.daily-dev/target-claude.sh || exit 1
   [ "$scope" = repository ] || { echo "User scope: no repository to refresh"; exit 0; }
   cd "$root" || exit 1
   ! git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)' || { echo "git tracks a resolver in .daily-dev; the project copy and the example left unchanged" >&2; exit 1; }
   ~/.daily-dev/bin/dd-config bin sync >/dev/null || exit 1
   ex=.daily-dev/config.example.json
   .daily-dev/bin/dd-config example > "$ex.dd-tmp" || { rm -f "$ex.dd-tmp"; exit 1; }
   if cmp -s "$ex.dd-tmp" "$ex"; then rm -f "$ex.dd-tmp"; echo "example: unchanged"; else mv "$ex.dd-tmp" "$ex"; echo "example: written"; fi
   for p in .daily-dev/bin/dd-config .daily-dev/bin/config.schema.json .daily-dev/bin/SHA256SUMS .daily-dev/config.local.json; do
     git check-ignore -q "$p" || echo "not ignored: $p"
   done
   ```

   When it says that git tracks a resolver, report that and leave the repository's settings as they are. Report each `not ignored` path as a problem: it would show up in commits. The restore writes the missing lines of `daily-dev.gitignore` into `.daily-dev/.gitignore` (SETUP.md Step 2), so a path that stays unignored has a line of the user's re-including it; name that line and leave it.
2. **MCP servers:** run the install block from [SETUP.md](SETUP.md) Step 10, "MCP Servers". It reads the `mcpServers.<name>.enabled` settings again, installs the servers that are now enabled with their current definitions from `mcp.json` and removes the ones the settings now disable, as SETUP.md Step 10 describes for each scope. When it adds a server that needs a sign-in, tell the user as SETUP.md Step 10 says.

Include the MCP servers added and removed in the final summary.

### Step 7: Save State

Write the full commit hash of `<pin>` to `claude.ref` in this install's record `$cfg`, which the target file `~/.daily-dev/target-claude.sh` names: `~/.daily-dev/config.json` for the User install, `~/.daily-dev/projects/<id>.json` for a Repository install. For a link-mode install, write the clone's HEAD after the fast-forward, `git -C ~/.daily-dev/repo rev-parse HEAD`, instead. An install that stayed ahead of the release keeps its `ref`. Remove `claude.lastUpdateHead` if the record still has it. Then run the [Record What Was Installed](SETUP.md#record-what-was-installed) block from SETUP.md Step 5 again, with the paths of Step 1, so that `claude.installed` lists what the install holds now. Change only these keys and keep every other value, for example:

```json
{
  "claude": {
    "excludeSkills": [],
    "ref": "<the 40-character hash>"
  }
}
```

Then remove the scratch folder `~/.daily-dev/update-tmp` that Phase 2 created.

If Phase 2 added new exclusions, merge them into `claude.excludeSkills` via Edit.

In Repository scope, changes to tracked files (`settings.json`, `.mcp.json`, a tracked `CLAUDE.md`, and the skills and scripts when `claude.skillsTracked` is `true`) show up in that repository: leave them uncommitted and tell the user to commit them.

If another install target is left, go back to Phase 1 Step 2 for it. The release that Phase 3 Step 1 extracted serves the later targets too. Report a summary of what was updated for each install target.

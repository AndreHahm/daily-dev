# daily-dev

The `daily-dev` command-line tool installs, updates, configures, checks, repairs, and uninstalls Daily-Dev for Claude Code and Codex.

It is under construction. It has `install`, `init`, `uninstall`, `update`, `config`, `doctor`, `repair`, `upstream`, `contribute`, `help`, and `version`; the other commands are still on the manual path in [SETUP.md](../SETUP.md).

## Install

The tool needs [uv](https://docs.astral.sh/uv/). `uv tool install` ignores `uv.lock`, so pin the dependencies with `constraints.txt`:

```sh
git clone https://github.com/AndreHahm/daily-dev.git ~/.daily-dev/repo
uv tool install --constraints ~/.daily-dev/repo/cli/constraints.txt ~/.daily-dev/repo/cli
daily-dev install
```

`daily-dev install` asks the questions SETUP.md asks, then installs one or both editions (`--edition claude|codex|all`) in User or Repository scope (`--scope`, `--root`). It is safe to repeat: a second run reports no changes, and a run that stopped partway resumes. When you choose fork mode and `~/.daily-dev/repo` is already a plain clone, it asks for your GitHub user with the other questions and rewrites the remotes as `upstream mode fork` does, refusing first when the clone has local changes or git cannot reach the fork, so fork mode is never recorded on a clone without a fork's remotes. To change the mode of a clone that already has fork remotes, use `daily-dev upstream mode`. `daily-dev init` prepares one repository's settings, as `/dd-config init` does.

`daily-dev uninstall` removes one install, as SETUP.md's Uninstall section does. It removes only what Daily-Dev added, moves it to the trash, and confirms the full removal list first. With several installs, it asks which one, or `--edition`, `--scope`, and `--root` name it. It keeps a skill you customized and the shared settings unless you agree, and it moves `~/.daily-dev` to the trash only when you answer that, after the last install. `--self` also runs `uv tool uninstall daily-dev`. When `install` finds an install in the other scope, it offers to uninstall that one first.

`daily-dev update` updates every install, the User installs first, from one commit: it fetches the Daily-Dev remote (`upstream` for a fork, `origin` otherwise) at its default branch and pins that commit. It first plans, writing nothing: for each install the migrations, the changelog since its last update, and what happens to each skill, with every question at once. Then it brings the clone to that commit, reinstalls daily-dev itself when you agree (`--yes` does not agree to that; `--allow-self-update` does) and hands over to the new one, and updates each install: migrations, skills, settings, ignore rules, instruction additions, hooks, permission presets, and MCP servers, each step safe to repeat. For a skill you customized it asks whether to merge, overwrite, skip, or exclude it, and it asks the same for a renamed or removed skill you changed, and for one that collides with a new upstream skill; `--yes` always takes the answer that keeps your work. A merge is prepared, never applied: `~/.daily-dev/merges/<run>/` holds each skill's old upstream, your copy, the new upstream, and a `result` folder with a `git merge-file` proposal for each file you both changed. Review and edit `result` (or let `/dd-update-daily-dev` do it), then `daily-dev update --finish-merges` installs it; it refuses while a conflict marker or a file the merge did not name remains, or while a conflict without markers (a binary file, a link, a file deleted on one side and changed on the other) lacks `"resolved": true` in `manifest.json`. A later update that answers the skill otherwise drops its merge, and a merge whose folder you delete is dropped too. Until then, that install keeps its `ref`, the commit it is at.

When a run stops for answers, it leaves `~/.daily-dev/update-state.json`, so the run that brings them updates to the same commit, and it refuses when an install changed in between; `--restart` plans again from a fresh fetch. An interrupted run resumes at the step that failed. A `--dry-run` writes nothing and leaves no run state, but it still fetches, so the plan is of the current head.

`daily-dev config` reads and changes Daily-Dev settings, as `/dd-config` does, by running the settings resolver: inside a repository its project copy in `.daily-dev/bin` (restored from the user copy when missing, and refused when git tracks it), outside one the user copy, which reads and writes only the user layer, even when the home folder is itself a repository. `get KEY...` and `show` print each value with the layer that set it, `validate` checks every layer, and `example` prints every setting with its default and description. `set KEY VALUE --layer local|team|user` and `unset KEY --layer ...` write one layer; the resolver checks the value and the layers a setting allows. A team write changes the tracked `.daily-dev.json`, so it asks first, a question only the user may answer: `--yes` cancels it. `--root` names another repository. A value that starts with `-` goes after `--`, as in `daily-dev config set --layer user -- commands.testSingle "-k {target}"`.

`daily-dev doctor` checks the install of each edition that applies here (`--all`: every recorded install), as `/dd-check-daily-dev` does, and changes nothing. It checks the prerequisites, the clone and its remote, pending migrations and updates, the skills, settings, ignore rules, instruction additions, hooks, managed rules, MCP servers, the resolver's copies and the settings they read, a repository that tracks `.daily-dev/`, records whose repository is gone, an unfinished update, pending and orphaned merges, and the CLI itself. For what install writes, it runs install's own step as a dry run with the install's recorded choices, so any change that step would make is a finding. Each finding is a problem or a note and names its fix: `repair` fixes it, `repair` asks first, it needs you, or `daily-dev update` does it. Doctor exits 1 when it finds a problem.

`daily-dev repair` runs doctor, then fixes what it can. It puts back what install writes without asking (a missing skill, setting, ignore rule, additions section, hook, managed rule, MCP server, or resolver copy), and never overwrites a skill you changed. It asks before it untracks a resolver, handoff, or retro ledger, adds ignore lines to a tracked `.gitignore`, trashes a leftover skill folder or an orphaned merge, drops the record of a repository that is gone, or unsets an invalid setting: each is a question only the user may answer, which `--yes` leaves alone. Every question comes before the first write, and doctor runs again at the end to report what is left.

`daily-dev upstream` shows the repo mode, the clone's remotes, and how far the clone is ahead of or behind each. `upstream mode clone|fork|source` switches the mode: clone to fork renames `origin` to `upstream` and adds your fork as `origin` (`--fork URL`, or it asks for your GitHub user, offering the one `gh` is signed in as, and checks that git reaches the fork first); fork to clone or source removes the fork's `origin` and renames `upstream` back to `origin`, keeping its fetched branches and tracking. Each switch sets `repoMode` and adds or removes `dd-contribute-daily-dev` in every install, keeping a copy you changed; when that step stops partway, running the same switch again finishes it. It refuses a clone with local changes or commits on no remote, and prints the remotes before and after, so the opposite switch undoes it. `upstream sync`, for a fork, fast-forwards the checked-out default branch to upstream's and pushes it to your fork; it refuses a branch that diverged.

`daily-dev contribute status` lists each installed skill that differs from the clone, file by file (added, changed, removed), for `/dd-contribute-daily-dev` to sort corrections from customizations. `contribute submit --skill NAME... --title TEXT --body-file FILE` commits only what the clone's folders of those skills hold, in both editions, never copying from an installed folder. It refuses links and ignored files there, shows the file list and diff stat, and asks first, a question only the user may answer. In a fork it commits on `improve/<skill>-<title>`, started from upstream's default branch so the pull request holds only those changes, pushes it, and opens the pull request against upstream with `gh`; in source mode it commits on the default branch, rebases onto `origin`, and pushes. The installs stay at their recorded `ref`, and the change reaches them with the next update. When the rebase brings in new commits it holds the push back: run `daily-dev update`, then `contribute submit --push-only`.

For agents and scripts:

- `--json` prints one JSON object; `--dry-run` lists the changes without writing them.
- `daily-dev version --json` also names, for each edition, the install that applies in the current directory (its scope, root, record, skills folder, and settings files, or null) and the clone with its `repoMode`. It only reads, so skills use it to find their install.
- `--answers FILE` answers questions from a JSON object of question id to answer, and `--yes` takes each recommended answer (an earlier recorded choice where there is one). Questions of one edition are named `<edition>.<id>`, such as `claude.secretProtection`.
- Without a terminal, a question with no answer ends the run with exit 4 and lists every open question. `update` also prints the plan those questions decide, as far as the answers given reach.
- Questions only the user may answer (project trust, team settings, reinstalling or uninstalling the tool itself, uninstalling the other scope's install, removing `~/.daily-dev`) never take `--yes`, or take only a safe answer such as Stop; an answers file carries them only with `--confirm-user-answers`.

## Development

The tool needs [uv](https://docs.astral.sh/uv/) at the version pinned in `pyproject.toml` (`[tool.uv] required-version`). Run these from this folder:

```sh
uv sync --locked
uv run daily-dev --help
uv run ruff check
uv run ruff format --check
uv run ty check
uv run pytest --cov
```

`uv run pytest --snapshot-update` refreshes the snapshots in `tests/__snapshots__/`, `tests/install/__snapshots__/`, and `tests/uninstall/__snapshots__/` after a deliberate change to the help text, to the files install generates, or to what uninstall leaves behind.

After a change to `uv.lock`, regenerate `constraints.txt` with `uv export --frozen --no-dev --no-emit-project --format requirements-txt -o constraints.txt`; CI checks that it matches.

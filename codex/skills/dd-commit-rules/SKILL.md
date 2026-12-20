---
name: dd-commit-rules
description: "Shared commit message rules and technical constraints, loaded before writing a commit message. Use when the user asks about \"commit message rules\", \"commit conventions\", or \"how to write a commit message\". Not typically invoked directly."
---

# Commit Rules

## Commit Message Rules

- Match the style from `git log -n 10 --oneline`, unless the project instructions state a commit-message convention: then follow that convention, because it is the project's stated decision and the log can hold commits from before it or from contributors who ignored it
- Concise and descriptive
- Imperative mood, present tense
- With type prefixes (Conventional Commits), prefer `fix:` over `feat:` when both fit. Never mark a commit as breaking, with `!` after the type or a `BREAKING CHANGE:` footer, unless the user confirms it: release tooling that reads Conventional Commits can treat the marker as a breaking change and raise the version for it: to a new major version, or, in projects still before 1.0, depending on how the tool is configured, to a new minor one.
- Read the commit settings first: run `.daily-dev/bin/dd-config get commit.subjectMaxLength commit.body` from the repository root, using `commit.subjectMaxLength` (default `100`) and `commit.body` (default `none`). Never run it while git tracks a resolver in `.daily-dev`, that is, while `git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\.daily-dev/bin(/|$)'` succeeds (a tracked file under `.daily-dev/bin`, or a committed link or submodule in `.daily-dev`, in any letter case): stop and report it, because anyone who can push could change a tracked resolver. If it is missing, restore it with `~/.daily-dev/bin/dd-config bin sync` and run it again; if the restore is missing or fails, as it does outside a git repository, use the defaults; if it exits 1, use the defaults and say that the project copy needs `~/.daily-dev/bin/dd-config bin sync` or Daily-Dev needs updating; on exit 2, stop and report its error. Mention any `warnings` it prints in one line. The two rules below follow them.
- Aim for at most `commit.subjectMaxLength` characters in the subject
- Follow `commit.body`: with `none`, add no commit description and summarize everything in the subject; with `allowed`, add a short body only when the subject cannot carry the reason for the change; with `required`, always add one
- When a commit includes changes written by someone who is not the commit's author, credit each of them with a trailer: `git commit -F .daily-dev/commit/message.txt --trailer 'Co-authored-by: Name <email>'`, one `--trailer` per person, writing each `'` in a name as `'\''`. Copy the name and email exactly from where their authorship is recorded (their commits, trailers, or a patch's `From:` header). Never guess an email, and give bot accounts no trailer.
- Never write an unfixed vulnerability into a commit message, and describe a security fix by the behavior it changes, not by how the flaw could be exploited. A pushed commit can be read by everyone with access to the repository, often before the fix ships. When the fault is in an upstream project, tell the user to report it through that project's private channel (its security policy or private vulnerability reporting) rather than in a commit.
- Don't reference Daily-Dev's working files, in `.daily-dev/` or the artifact root (filenames, requirement IDs, shell references, headings), in commit messages. Gitignored files are missing for anyone reading without local copies, and a tracked artifact root holds working notes that move or get deleted, so these references would not stay meaningful.
- Never put absolute machine-local paths (home directories such as `/Users/<name>` or `/home/<name>`, `~/`, temp directories such as `/tmp/` and `/var/folders/`), environment dumps, tokens, keys, or credentials in a commit message; write a path in its repository-relative form or drop it. Pasted command or test output routinely carries the user's home path and username, and a pushed message cannot be taken back.

## Technical Constraints

- Pass the commit message to git as data, so the shell never interprets it. Inside double quotes the shell expands `` `cmd` ``, `$(cmd)`, and `$VAR`, so a subject that names code in backticks runs that code and splices its output into the message. Write the full message (subject, then a blank line and the body when there is one) with `apply_patch` to `.daily-dev/commit/message.txt` at the repository root, then run `git commit -F .daily-dev/commit/message.txt` from the repository root, adding `--trailer` as needed. Commit only after the write succeeded, because a failed write leaves the message of an earlier run in that file, and remove the file once the commit succeeded (`rm -f .daily-dev/commit/message.txt`). When `apply_patch` is unavailable, pass the message with `-m` in single quotes, writing each `'` inside it as `'\''`, and a body as a second `-m`. If neither carries the full message, stop and report; never shorten the message. In codex-cli 0.173.0 `workspace-write`, `.git` is mounted read-only, so a commit fails inside that sandbox whichever way the message is passed and has to run outside it (checked 2026-12-20).
- Before committing, check for a detached HEAD: `git symbolic-ref -q HEAD` exits non-zero. A commit made there belongs to no branch and is easily lost at the next checkout, so first create a feature branch with a meaningful name (`git checkout -b '<name>'` keeps the staged changes), or ask with `request_user_input`. The exception is an operation in progress that expects detached commits: a rebase (`test -d "$(git rev-parse --git-path rebase-merge)"`, or `rebase-apply` in its place) or a bisect (`test -f "$(git rev-parse --git-path BISECT_LOG)"`).
- To commit only some of the staged entries and leave the others staged, commit from a temporary copy of the index from which the others are removed, in one shell command from the repository root, whether a committed file was staged whole or in part:

  ```bash
  T=$(mktemp "${TMPDIR:-/tmp}/daily-dev-index.XXXXXX") &&
  cp "$(git rev-parse --git-path index)" "$T" &&
  GIT_INDEX_FILE="$T" git reset -q -- '<staged path left out>' ... &&
  GIT_INDEX_FILE="$T" git commit -F .daily-dev/commit/message.txt
  rc=$?; rm -f "$T"; test "$rc" -eq 0
  ```

  Add `--trailer` to that commit as needed. The real index keeps the left-out entries staged, the committed entries match the new HEAD, and unstaged changes stay in the working tree (git 2.56.1, checked 2026-12-20). Do not pass the paths after `--` instead: git then commits each path's working-tree content, not its staged content, so unstaged hunks would ride into the commit.
- Never bypass commit signing (`--no-gpg-sign`, `-c commit.gpgsign=false`). If signing fails, use `request_user_input` to let the user resolve it—they may need to approve a key prompt.
- Never pass `--no-verify` (or `-n`) to skip the commit hooks. When a hook fails, fix the cause it reports and commit again. When a hook modified files (a formatter, for example), stage its changes only to files already in this commit and commit again; leave any other file it touched unstaged and tell the user, because it may hold unrelated work.
